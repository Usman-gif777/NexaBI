import logging
import math
import time
import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError, StorageError
from app.models.data_source import DataSource, DataSourceStatus
from app.models.worksheet import (
    ColumnProfile,
    Worksheet,
    WorksheetColumn,
    WorksheetProfile,
)
from app.modules.ingestion.exceptions import CorruptedFileError, ProcessingLimitError
from app.modules.ingestion.readers.factory import open_reader
from app.modules.ingestion.services.ingestion_service import (
    SheetAnalysis,
    analyze_sheet,
    read_page,
)
from app.modules.ingestion.services.profiling_service import jsonable
from app.repositories.data_source_repository import DataSourceRepository
from app.repositories.worksheet_repository import WorksheetRepository
from app.schemas.worksheet import (
    ColumnProfileRead,
    ColumnRead,
    HeaderCandidateRead,
    HeaderDetectionRead,
    PreviewRead,
    PreviewRow,
    WorksheetProfileRead,
)
from app.storage.base import StorageService

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=UTC)


class WorksheetService:
    def __init__(self, sources: DataSourceRepository, worksheets: WorksheetRepository, storage: StorageService) -> None:
        self.sources = sources
        self.worksheets = worksheets
        self.storage = storage
        self.settings = get_settings()

    # -- lookups ---------------------------------------------------------------
    def _source(self, data_source_id: uuid.UUID) -> DataSource:
        ds = self.sources.get(data_source_id)
        if ds is None:
            raise NotFoundError(f"Data source {data_source_id} was not found.")
        return ds

    def get(self, worksheet_id: uuid.UUID) -> Worksheet:
        ws = self.worksheets.get(worksheet_id)
        if ws is None:
            raise NotFoundError(f"Worksheet {worksheet_id} was not found.")
        return ws

    def list_for_source(self, data_source_id: uuid.UUID) -> list[Worksheet]:
        self._source(data_source_id)
        return list(self.worksheets.list_for_source(data_source_id))

    def _open(self, ds: DataSource):
        if not self.storage.exists(ds.storage_key):
            raise NotFoundError("The stored file is missing from storage.")
        return open_reader(ds.file_extension, self.storage.resolve_local_path(ds.storage_key), ds.original_filename.rsplit(".", 1)[0][:100] or "Sheet1")

    # -- processing --------------------------------------------------------------
    def _begin(self, ds: DataSource) -> None:
        if ds.status == DataSourceStatus.PROCESSING.value:
            started = _aware(ds.processing_started_at)
            stale = started is None or _now() - started > timedelta(seconds=self.settings.processing_timeout_seconds * 2)
            if not stale:
                raise ConflictError("This data source is already being processed.")
        ds.status = DataSourceStatus.PROCESSING.value
        ds.processing_started_at = _now()
        ds.processing_completed_at = None
        ds.processing_error = None
        self.sources.commit()

    def _fail_source(self, ds: DataSource, message: str) -> None:
        self.sources.rollback()
        ds.status = DataSourceStatus.FAILED.value
        ds.processing_error = message
        ds.processing_completed_at = _now()
        self.sources.commit()

    def process(self, data_source_id: uuid.UUID) -> DataSource:
        ds = self._source(data_source_id)
        self._begin(ds)
        s = self.settings
        deadline = time.monotonic() + s.processing_timeout_seconds
        try:
            with self._open(ds).session() as reader:
                sheets = reader.list_sheets()
                if len(sheets) > s.max_worksheets:
                    raise ProcessingLimitError(f"The workbook has {len(sheets)} worksheets; the limit is {s.max_worksheets}.")
                existing = {w.name: w for w in self.worksheets.list_for_source(ds.id)}
                outcomes: list[tuple] = []
                for info in sheets:
                    manual = existing[info.name].header_row if info.name in existing and existing[info.name].header_source == "manual" else None
                    try:
                        a = analyze_sheet(reader, info.name, max_rows=s.max_process_rows, max_columns=s.max_process_columns,
                                          manual_header_row=manual, deadline=deadline)
                        outcomes.append((info, a, None))
                    except AppError as exc:
                        outcomes.append((info, None, exc.message))
        except NotFoundError:
            self._fail_source(ds, "The stored file is missing from storage.")
            return self._source(data_source_id)
        except AppError as exc:
            self._fail_source(ds, exc.message)
            return self._source(data_source_id)
        except Exception:
            logger.exception("Unexpected processing failure")
            self._fail_source(ds, "An unexpected error occurred while processing the file.")
            return self._source(data_source_id)

        try:
            names = {i.name for i, _, _ in outcomes}
            for name, w in existing.items():
                if name not in names:
                    self.worksheets.delete(w)
            self.worksheets.flush()
            for info, analysis, error in outcomes:
                ws = existing.get(info.name)
                if ws is None:
                    ws = Worksheet(data_source_id=ds.id, name=info.name, position=info.position,
                                   is_hidden=info.is_hidden, is_selected=not info.is_hidden)
                    self.worksheets.add(ws)
                ws.position, ws.is_hidden = info.position, info.is_hidden
                self._apply(ws, analysis, error)
            ok = sum(1 for _, a, e in outcomes if e is None)
            failed = len(outcomes) - ok
            if outcomes and failed == len(outcomes):
                ds.status = DataSourceStatus.FAILED.value
                ds.processing_error = "No worksheet could be processed."
            elif failed:
                ds.status = DataSourceStatus.PARTIALLY_PROCESSED.value
                ds.processing_error = f"{failed} of {len(outcomes)} worksheet(s) could not be processed."
            else:
                ds.status = DataSourceStatus.PROCESSED.value
                ds.processing_error = None
            ds.processing_version += 1
            ds.processing_completed_at = _now()
            self.sources.commit()
        except Exception:
            logger.exception("Persisting processing results failed")
            self._fail_source(ds, "Processing results could not be saved.")
        self.sources.expire_all()  # relationship collections loaded before processing are stale
        return self._source(data_source_id)

    def _apply(self, ws: Worksheet, a: SheetAnalysis | None, error: str | None) -> None:
        if error is not None:  # keep previous derived data, mark the sheet failed
            ws.status, ws.error_message = "failed", error
            return
        ws.error_message = None
        ws.is_truncated = a.truncated
        if a.empty:
            ws.status = "empty"
            ws.columns.clear()
            ws.profile = None
            self.worksheets.flush()
            ws.total_rows = ws.total_columns = 0
            ws.header_row = ws.detected_header_row = None
            ws.header_confidence, ws.needs_header_confirmation, ws.header_detection = None, False, None
            ws.header_source = "detected"
            ws.is_selected = False
            return
        d = a.detection
        ws.status = "processed"
        ws.detected_header_row, ws.header_row, ws.header_source = d.header_row, a.header_row, a.header_source
        ws.header_confidence = d.confidence
        ws.needs_header_confirmation = d.needs_confirmation if a.header_source == "detected" else False
        ws.header_detection = {"candidates": [c.__dict__ for c in d.candidates]}
        ws.profile = None
        self.worksheets.flush()
        p = a.profile
        ws.total_rows, ws.total_columns = p.stats["total_rows"], p.stats["total_columns"]
        # Columns are matched by sheet position and updated in place so their ids stay stable
        # across reprocessing (calculation definitions reference column ids).
        existing = {c.position: c for c in ws.columns}
        keep: set[int] = set()
        for r in p.columns:
            cd, t, st = r.definition, r.type, r.stats
            col = existing.get(cd.position)
            if col is None:
                col = WorksheetColumn(position=cd.position)
                ws.columns.append(col)
            keep.add(cd.position)
            col.column_reference, col.original_name = cd.column_reference, cd.original_name
            col.display_name = cd.display_name
            col.is_blank_header, col.is_duplicate_header = cd.is_blank_header, cd.is_duplicate_header
            col.inferred_type, col.physical_type = t.inferred_type, t.physical_type
            col.semantic_type, col.type_confidence = t.semantic_type, t.confidence
            values = {
                "non_empty_count": st["non_empty_count"], "empty_count": st["empty_count"], "null_pct": st["null_pct"],
                "distinct_count": st["distinct_count"], "unique_pct": st["unique_pct"],
                "duplicate_values": st["duplicate_values"], "min_value": st.get("min"), "max_value": st.get("max"),
                "mean_value": st.get("mean"), "median_value": st.get("median"), "sum_value": st.get("sum"),
                "earliest": st.get("earliest"), "latest": st.get("latest"),
                "sample_values": st["sample_values"], "additional_statistics": st["additional"],
            }
            if col.profile is None:
                col.profile = ColumnProfile(**values)
            else:  # update in place (the unique column_id constraint forbids replacing it mid-flush)
                for key, value in values.items():
                    setattr(col.profile, key, value)
        for position, col in existing.items():
            if position not in keep:
                ws.columns.remove(col)
        self.worksheets.flush()
        s = p.stats
        ws.profile = WorksheetProfile(
            total_rows=s["total_rows"], total_columns=s["total_columns"], empty_rows=s["empty_rows"],
            empty_columns=s["empty_columns"], non_empty_cells=s["non_empty_cells"], missing_cells=s["missing_cells"],
            duplicate_rows=s["duplicate_rows"], completeness_pct=s["completeness_pct"], formula_cells=s["formula_cells"],
            uncached_formula_cells=s["uncached_formula_cells"], error_cells=s["error_cells"],
            quality_indicators=p.quality, profiled_at=_now(),
        )

    def reprocess_worksheet(self, worksheet_id: uuid.UUID, *, header_row: int | None | str = "keep") -> Worksheet:
        """Re-analyse one sheet. header_row: 'keep' = current configuration, None = auto, int = manual."""
        ws = self.get(worksheet_id)
        ds = self._source(ws.data_source_id)
        if ds.status == DataSourceStatus.PROCESSING.value and _aware(ds.processing_started_at) and \
                _now() - _aware(ds.processing_started_at) < timedelta(seconds=self.settings.processing_timeout_seconds * 2):
            raise ConflictError("This data source is already being processed.")
        if header_row == "keep":
            manual = ws.header_row if ws.header_source == "manual" else None
        else:
            manual = header_row
        s = self.settings
        try:
            with self._open(ds).session() as reader:
                analysis = analyze_sheet(reader, ws.name, max_rows=s.max_process_rows, max_columns=s.max_process_columns,
                                         manual_header_row=manual, deadline=time.monotonic() + s.processing_timeout_seconds)
        except CorruptedFileError as exc:
            ws.status, ws.error_message = "failed", exc.message
            self.worksheets.commit()
            raise
        except KeyError as exc:
            raise NotFoundError("The worksheet no longer exists in the stored file.") from exc
        try:
            self._apply(ws, analysis, None)
            self.worksheets.commit()
        except Exception as exc:
            self.worksheets.rollback()
            logger.exception("Reprocess persist failed")
            raise StorageError("The worksheet could not be saved; no changes were made.") from exc
        return self.get(worksheet_id)

    # -- simple updates ------------------------------------------------------------
    def set_selection(self, worksheet_id: uuid.UUID, selected: bool) -> Worksheet:
        ws = self.get(worksheet_id)
        ws.is_selected = selected
        self.worksheets.commit()
        return self.get(worksheet_id)

    def set_header(self, worksheet_id: uuid.UUID, header_row: int | None) -> Worksheet:
        self.get(worksheet_id)
        return self.reprocess_worksheet(worksheet_id, header_row=header_row)

    def header_detection(self, worksheet_id: uuid.UUID) -> HeaderDetectionRead:
        ws = self.get(worksheet_id)
        cands = (ws.header_detection or {}).get("candidates", [])
        return HeaderDetectionRead(
            worksheet_id=ws.id, detected_header_row=ws.detected_header_row, header_row=ws.header_row,
            source=ws.header_source, confidence=ws.header_confidence, needs_confirmation=ws.needs_header_confirmation,
            candidates=[HeaderCandidateRead(**c) for c in cands],
        )

    # -- reads ----------------------------------------------------------------------
    def _require_processed(self, ws: Worksheet) -> None:
        if ws.status != "processed":
            raise ConflictError(f"Worksheet is {ws.status}; it has no data to show.")

    def columns(self, worksheet_id: uuid.UUID) -> list[WorksheetColumn]:
        return list(self.get(worksheet_id).columns)

    def profile(self, worksheet_id: uuid.UUID) -> WorksheetProfileRead:
        ws = self.get(worksheet_id)
        self._require_processed(ws)
        p = ws.profile
        return WorksheetProfileRead(
            worksheet_id=ws.id, total_rows=p.total_rows, total_columns=p.total_columns, empty_rows=p.empty_rows,
            empty_columns=p.empty_columns, non_empty_cells=p.non_empty_cells, missing_cells=p.missing_cells,
            duplicate_rows=p.duplicate_rows, completeness_pct=p.completeness_pct, formula_cells=p.formula_cells,
            uncached_formula_cells=p.uncached_formula_cells, error_cells=p.error_cells, is_truncated=ws.is_truncated,
            quality_indicators=p.quality_indicators, columns=[self._col_profile(c) for c in ws.columns],
            profiled_at=p.profiled_at, profile_version=p.profile_version,
        )

    @staticmethod
    def _col_profile(c: WorksheetColumn) -> ColumnProfileRead:
        p = c.profile
        return ColumnProfileRead(
            column_id=c.id, display_name=c.display_name, inferred_type=c.inferred_type,
            non_empty_count=p.non_empty_count, empty_count=p.empty_count, null_pct=p.null_pct,
            distinct_count=p.distinct_count, unique_pct=p.unique_pct, duplicate_values=p.duplicate_values,
            min_value=p.min_value, max_value=p.max_value, mean_value=p.mean_value, median_value=p.median_value,
            sum_value=p.sum_value, earliest=p.earliest, latest=p.latest, sample_values=p.sample_values,
            additional_statistics=p.additional_statistics,
        )

    def column_profile(self, worksheet_id: uuid.UUID, column_id: uuid.UUID) -> ColumnProfileRead:
        ws = self.get(worksheet_id)
        for c in ws.columns:
            if c.id == column_id:
                return self._col_profile(c)
        raise NotFoundError(f"Column {column_id} was not found in this worksheet.")

    def preview(self, worksheet_id: uuid.UUID, page: int, page_size: int, search: str | None) -> PreviewRead:
        ws = self.get(worksheet_id)
        self._require_processed(ws)
        header = ws.header_row or 0
        cols = list(ws.columns)
        search = search.strip() if search else None
        search = search or None
        with self._open(self._source(ws.data_source_id)).session() as reader:
            if search:
                scan = reader.scan(ws.name, start_row=header + 1, max_rows=max(ws.total_rows, 1))
                idxs = [c.position - 1 for c in cols]
                needle = search.casefold()
                matched = []
                for i, row in enumerate(scan.rows):
                    vals = [(row[j] if j < len(row) else None) for j in idxs]
                    if any(v is not None and needle in str(v).casefold() for v in vals):
                        matched.append((header + 1 + i, vals))
                total = len(matched)
                chunk = matched[(page - 1) * page_size: page * page_size]
            else:
                total = ws.total_rows
                offset = (page - 1) * page_size
                rows = read_page(reader, ws.name, header, cols, offset, page_size) if offset < total else []
                chunk = [(header + 1 + offset + i, r) for i, r in enumerate(rows)]
        return PreviewRead(
            worksheet_id=ws.id, columns=[ColumnRead.model_validate(c) for c in cols],
            rows=[PreviewRow(row_number=n, values=[jsonable(v) for v in vals]) for n, vals in chunk],
            page=page, page_size=page_size, total_rows=total, total_pages=math.ceil(total / page_size) if total else 0,
            search=search, is_truncated=ws.is_truncated,
        )
