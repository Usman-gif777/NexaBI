"""Pure analysis of one worksheet: header detection -> columns -> types -> profile. No database."""

from dataclasses import dataclass, field
from typing import Any

from app.modules.ingestion.exceptions import InvalidHeaderRowError
from app.modules.ingestion.readers.base import SheetReader
from app.modules.ingestion.services.column_detection import build_columns
from app.modules.ingestion.services.header_detection import (
    SAMPLE_ROWS,
    HeaderDetection,
    detect_header,
)
from app.modules.ingestion.services.profiling_service import (
    ProfileResult,
    profile_table,
)


@dataclass
class SheetAnalysis:
    empty: bool
    detection: HeaderDetection | None
    header_row: int  # effective (0 = none)
    header_source: str  # 'detected' | 'manual'
    truncated: bool
    rows_scanned: int
    profile: ProfileResult | None = None
    warnings: list[str] = field(default_factory=list)


def analyze_sheet(
    reader: SheetReader,
    sheet_name: str,
    *,
    max_rows: int,
    max_columns: int,
    manual_header_row: int | None = None,
    deadline: float | None = None,
) -> SheetAnalysis:
    sample = reader.read_sample(sheet_name, SAMPLE_ROWS)
    if not any(v is not None for row in sample for v in row):
        scan = reader.scan(sheet_name, max_rows=max_rows, deadline=deadline)
        if not any(v is not None for row in scan.rows for v in row):
            return SheetAnalysis(True, None, 0, "detected", False, 0)
        sample = scan.rows[:SAMPLE_ROWS]
    detection = detect_header(sample)
    if manual_header_row is not None:
        header_row, source = manual_header_row, "manual"
    else:
        header_row, source = detection.header_row, "detected"
    scan = reader.scan(sheet_name, start_row=1, max_rows=max_rows + header_row,
                       meta_from_row=header_row + 1, deadline=deadline)
    rows = scan.rows
    if header_row > len(rows):
        raise InvalidHeaderRowError(f"Header row {header_row} is beyond the last row with data ({len(rows)}).")
    header = rows[header_row - 1] if header_row > 0 else None
    if header_row > 0 and header is not None and not any(v is not None for v in header):
        raise InvalidHeaderRowError(f"Row {header_row} is empty and cannot be used as the header.")
    data_rows = rows[header_row:]
    while data_rows and not any(v is not None for v in data_rows[-1]):
        data_rows.pop()
    columns = build_columns(header, data_rows, max_columns)
    profile = profile_table(
        columns, data_rows, parse_text=reader.parse_text, meta=scan.meta,
        truncated=scan.truncated, file_warnings=reader.warnings, has_header=header_row > 0,
    )
    return SheetAnalysis(False, detection, header_row, source, scan.truncated, len(data_rows), profile)


def read_page(reader: SheetReader, sheet_name: str, header_row: int, columns: list[Any], offset: int, limit: int) -> list[list[Any]]:
    """Rows of the table (restricted to the stored columns) for preview."""
    start = header_row + 1 + offset
    scan = reader.scan(sheet_name, start_row=start, max_rows=limit)
    idxs = [c.position - 1 for c in columns]
    return [[(r[i] if i < len(r) else None) for i in idxs] for r in scan.rows]
