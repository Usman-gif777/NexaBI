"""Loads one worksheet from managed storage into a typed Dataset (read-only, single file pass)."""

import threading
import time
import uuid
from collections import OrderedDict

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.dataset import (
    ColumnData,
    ColumnSpec,
    Dataset,
    MeasureDef,
    build_column,
)
from app.modules.bi_engine.schemas.common import WarningItem
from app.modules.ingestion.readers.factory import open_reader
from app.repositories.bi_repository import BIRepository
from app.storage.base import StorageService

# Scanning a large workbook dominates every dashboard evaluation, and one dashboard evaluates many widgets. The scanned
# rows are kept briefly in memory, read-only, keyed by file, sheet, header row and processing version (stored files are never modified,
# a replaced file is a new storage key), so stale rows cannot be served. Bounded by cells (not entries) so a huge workbook cannot exhaust memory.
_CACHE_MAX_CELLS = 4_000_000
_scan_cache: "OrderedDict[tuple, tuple[list[tuple], object, int]]" = OrderedDict()
_scan_lock = threading.Lock()


def clear_scan_cache() -> None:
    with _scan_lock:
        _scan_cache.clear()


def _cache_get(key: tuple):  # type: ignore[no-untyped-def]
    with _scan_lock:
        hit = _scan_cache.get(key)
        if hit is not None:
            _scan_cache.move_to_end(key)
        return hit


def _cache_put(key: tuple, rows: list, parse_text: object) -> None:
    cells = len(rows) * (len(rows[0]) if rows else 1)
    if cells > _CACHE_MAX_CELLS:
        return
    with _scan_lock:
        _scan_cache[key] = (rows, parse_text, cells)
        while sum(v[2] for v in _scan_cache.values()) > _CACHE_MAX_CELLS and len(_scan_cache) > 1:
            _scan_cache.popitem(last=False)


class DatasetLoader:
    def __init__(self, storage: StorageService, bi: BIRepository) -> None:
        self.storage, self.bi, self.settings = storage, bi, get_settings()

    def _warnings(self, ws: Worksheet) -> list[WarningItem]:
        out: list[WarningItem] = []
        if ws.is_truncated:
            out.append(WarningItem(code="truncated", message=(
                "This worksheet is larger than the processing limit. Results cover only the analysed rows "
                f"({ws.total_rows:,}), not the whole worksheet.")))
        if ws.needs_header_confirmation and ws.header_source == "detected":
            out.append(WarningItem(code="header_unconfirmed", message=(
                "The header row of this worksheet was detected with low confidence and has not been confirmed.")))
        if ws.profile and ws.profile.uncached_formula_cells:
            out.append(WarningItem(code="uncached_formulas", message=(
                f"{ws.profile.uncached_formula_cells} formula cell(s) have no stored result in the file and are empty here.")))
        return out

    def warnings_for(self, ws: Worksheet) -> list[WarningItem]:
        """Data-quality warnings that apply to every calculation on this worksheet."""
        return self._warnings(ws)

    def _require(self, ws: Worksheet) -> None:
        if ws.status != "processed":
            raise ConflictError(f"Worksheet is {ws.status}; it has no data to calculate on.")

    def _measures(self, worksheet_id: uuid.UUID) -> list[MeasureDef]:
        return [MeasureDef(str(m.id), m.name, m.expression) for m in self.bi.list_measures(worksheet_id, active_only=True)]

    def _version(self, ws: Worksheet) -> dict:
        ds = ws.data_source
        return {"processing_version": ds.processing_version, "worksheet_updated_at": ws.updated_at.isoformat(),
                "total_rows": ws.total_rows}

    def schema_only(self, ws: Worksheet) -> Dataset:
        """Zero-row dataset with real column types; used to validate definitions without reading the file."""
        self._require(ws)
        cols = [ColumnData(str(c.id), c.display_name, c.inferred_type, [], "column", c.position,
                           "percentage_points" if c.inferred_type == "percentage" else None) for c in ws.columns]
        return Dataset(worksheet_id=str(ws.id), worksheet_name=ws.name, columns=cols, row_numbers=[],
                       measures=self._measures(ws.id))

    def load(self, ws: Worksheet) -> Dataset:
        self._require(ws)
        source = ws.data_source
        if not self.storage.exists(source.storage_key):
            raise NotFoundError("The stored file is missing from storage.")
        header = ws.header_row or 0
        deadline = time.monotonic() + self.settings.calculation_timeout_seconds
        v = self._version(ws)
        key = (source.storage_key, ws.name, header, v["processing_version"], v["worksheet_updated_at"], v["total_rows"])
        hit = _cache_get(key)
        if hit is not None:
            rows, parse_text = hit[0], hit[1]
        else:
            reader = open_reader(source.file_extension, self.storage.resolve_local_path(source.storage_key),
                                 source.original_filename.rsplit(".", 1)[0][:100] or "Sheet1")
            try:
                with reader.session():
                    scan = reader.scan(ws.name, start_row=1, max_rows=self.settings.max_process_rows + header,
                                       deadline=deadline)
            except KeyError as exc:
                raise ConflictError("The stored file no longer contains this worksheet. Reprocess the data source first.") from exc
            rows = scan.rows[header:]
            while rows and not any(v is not None for v in rows[-1]):
                rows.pop()
            parse_text = reader.parse_text
            if len(rows) == ws.total_rows:
                _cache_put(key, rows, parse_text)
        if len(rows) != ws.total_rows:
            raise ConflictError("The stored file no longer matches the processed worksheet. Reprocess the data source first.")
        by_id = {str(c.id): c for c in ws.columns}

        def builder(spec: ColumnSpec) -> ColumnData:
            c = by_id[spec.id]
            idx = c.position - 1
            cells = [(r[idx] if idx < len(r) else None) for r in rows]
            return build_column(spec.id, c.display_name, c.position, cells, parse_text)

        return Dataset(
            worksheet_id=str(ws.id), worksheet_name=ws.name, row_numbers=[header + 1 + i for i in range(len(rows))],
            lazy_specs=[ColumnSpec(str(c.id), c.display_name, c.position) for c in ws.columns], builder=builder,
            measures=self._measures(ws.id), is_truncated=ws.is_truncated, warnings=self._warnings(ws),
            deadline=deadline, data_source_filename=source.original_filename, data_version=self._version(ws),
        )
