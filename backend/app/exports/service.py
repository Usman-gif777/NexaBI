"""Creates, stores, serves and expires export files. Rendering runs on a worker thread with a timeout and a concurrency
cap; nothing here touches the BI engine except through ExportDataBuilder."""

import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from io import BytesIO

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.exports.data import ExDoc, ExportDataBuilder
from app.exports.errors import (
    ExportBusyError,
    ExportError,
    ExportExpiredError,
    ExportRenderError,
    ExportTooLargeError,
)
from app.exports.schemas import ExportRead, ExportRequest
from app.models.export import Export
from app.repositories.export_repository import ExportRepository
from app.storage.base import StorageService

_pool: ThreadPoolExecutor | None = None
_slots: threading.BoundedSemaphore | None = None
_lock = threading.Lock()


def _executor(n: int) -> tuple[ThreadPoolExecutor, threading.BoundedSemaphore]:
    global _pool, _slots
    with _lock:
        if _pool is None or _slots is None:
            _pool = ThreadPoolExecutor(max_workers=n, thread_name_prefix="nexabi-export")
            _slots = threading.BoundedSemaphore(n)
        return _pool, _slots


def render(doc: ExDoc, req: ExportRequest) -> tuple[bytes, str, str]:
    """(file bytes, content type, extension). One renderer per format; each is pure (no DB, no network)."""
    if req.format == "pdf":
        from app.exports.pdf import PdfReport

        return PdfReport(doc, req).render(), "application/pdf", "pdf"
    if req.format == "png":
        from app.exports.image import render_png

        return render_png(doc, req)
    if req.format == "pptx":
        from app.exports.pptx_export import render_pptx

        return render_pptx(doc, req), "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"
    if req.format == "xlsx":
        from app.exports.xlsx_export import render_xlsx

        return render_xlsx(doc, req), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    from app.exports.csv_export import render_csv

    return render_csv(doc, req), "text/csv; charset=utf-8", "csv"


def safe_filename(name: str, ext: str, now: datetime) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-._")[:60] or "dashboard"
    return f"{base}-{now:%Y%m%d-%H%M}.{ext}"


class ExportService:
    def __init__(self, repo: ExportRepository, storage: StorageService, builder: ExportDataBuilder, settings: Settings) -> None:
        self.repo, self.storage, self.builder, self.settings = repo, storage, builder, settings

    # ------------------------------------------------------------------ housekeeping
    def cleanup_expired(self) -> int:
        removed = 0
        for e in self.repo.expired(datetime.now(UTC)):
            if e.storage_key:
                with suppress(Exception):  # a missing file must not block removing the record
                    self.storage.delete(e.storage_key)
            self.repo.delete(e)
            removed += 1
        return removed

    # ------------------------------------------------------------------ create
    def create(self, dashboard_id: uuid.UUID, req: ExportRequest) -> ExportRead:
        self.cleanup_expired()
        pool, slots = _executor(self.settings.export_max_concurrent)
        if not slots.acquire(blocking=False):
            raise ExportBusyError("Other exports are running. Try again in a moment.")
        started = time.perf_counter()
        now = datetime.now(UTC)
        try:
            doc = self.builder.build(dashboard_id, req)  # may raise 404 / invalid / too large: nothing is recorded
            try:
                data, ctype, ext = pool.submit(render, doc, req).result(timeout=self.settings.export_timeout_seconds)
            except FutureTimeout as exc:
                raise ExportRenderError("The export took too long and was stopped. Export fewer pages or widgets.") from exc
            except AppError:
                raise
            except Exception as exc:
                raise ExportRenderError("The file could not be generated. Nothing was exported.") from exc
            if len(data) > self.settings.export_max_bytes:
                raise ExportTooLargeError(f"The file would be larger than {self.settings.export_max_bytes // (1024 * 1024)} MB.")
        except ExportError as exc:
            return self._record_failure(dashboard_id, req, exc, started, now)
        finally:
            slots.release()
        key = f"exports/{uuid.uuid4().hex}.{ext}"
        self.storage.save(key, BytesIO(data), self.settings.export_max_bytes)
        row = self.repo.add(Export(
            dashboard_id=dashboard_id, format=req.format, status="completed", filename=safe_filename(doc.name, ext, now),
            storage_key=key, content_type=ctype, size_bytes=len(data), dashboard_version=doc.version, scope_label=doc.scope_label[:300],
            duration_ms=int((time.perf_counter() - started) * 1000), created_at=now,
            expires_at=now + timedelta(minutes=self.settings.export_ttl_minutes),
        ))
        return self._read(row)

    def _record_failure(self, dashboard_id: uuid.UUID, req: ExportRequest, exc: ExportError, started: float, now: datetime) -> ExportRead:
        """Rendering/limit failures are recorded so the UI can show the reason and offer a retry. Validation failures
        that mean 'wrong request' (invalid scope, stale version, not found) are plain HTTP errors instead."""
        if exc.code in ("export_invalid",):
            raise exc
        version = self.builder.dashboards.read(dashboard_id).config_version
        row = self.repo.add(Export(
            dashboard_id=dashboard_id, format=req.format, status="failed", dashboard_version=version, scope_label="",
            error_code=exc.code, error_message=exc.message[:300], duration_ms=int((time.perf_counter() - started) * 1000),
            created_at=now, expires_at=now + timedelta(minutes=self.settings.export_ttl_minutes),
        ))
        return self._read(row)

    # ------------------------------------------------------------------ read / download
    def _read(self, e: Export) -> ExportRead:
        r = ExportRead.model_validate(e)
        r.download_url = f"/api/v1/exports/{e.id}/download" if e.status == "completed" else None
        return r

    def _live(self, export_id: uuid.UUID) -> Export:
        e = self.repo.get(export_id)
        if e is None:
            raise NotFoundError("This export was not found.")
        expires = e.expires_at if e.expires_at.tzinfo else e.expires_at.replace(tzinfo=UTC)  # SQLite drops the zone
        if expires <= datetime.now(UTC):
            self.cleanup_expired()
            raise ExportExpiredError("This export has expired. Generate it again.")
        return e

    def get(self, export_id: uuid.UUID) -> ExportRead:
        return self._read(self._live(export_id))

    def file_of(self, export_id: uuid.UUID) -> tuple[str, str, str]:
        """(local path, filename, content type) for streaming; the path is never shown to a client."""
        e = self._live(export_id)
        if e.status != "completed" or not e.storage_key or not self.storage.exists(e.storage_key):
            raise NotFoundError("This export has no file.")
        return str(self.storage.resolve_local_path(e.storage_key)), e.filename or "export", e.content_type or "application/octet-stream"
