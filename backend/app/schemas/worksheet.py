import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.data_source import DataSourceRead


class WorksheetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    data_source_id: uuid.UUID
    name: str
    position: int
    is_hidden: bool
    is_selected: bool
    status: str
    error_message: str | None
    detected_header_row: int | None
    header_row: int | None
    header_source: str
    header_confidence: float | None
    needs_header_confirmation: bool
    total_rows: int
    total_columns: int
    is_truncated: bool
    updated_at: datetime


class ProcessResponse(BaseModel):
    data_source: DataSourceRead
    worksheets: list[WorksheetRead]


class SelectionUpdate(BaseModel):
    is_selected: bool


class HeaderUpdate(BaseModel):
    # 0 = the sheet has no header row; null = go back to automatic detection
    header_row: int | None = Field(ge=0, le=100000)


class HeaderCandidateRead(BaseModel):
    row: int
    score: float
    preview: list[str]
    reasons: list[str]


class HeaderDetectionRead(BaseModel):
    worksheet_id: uuid.UUID
    detected_header_row: int | None
    header_row: int | None
    source: str
    confidence: float | None
    needs_confirmation: bool
    candidates: list[HeaderCandidateRead]


class ColumnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    column_reference: str
    original_name: str | None
    display_name: str
    is_blank_header: bool
    is_duplicate_header: bool
    inferred_type: str
    physical_type: str
    semantic_type: str | None
    type_confidence: float | None


class ColumnProfileRead(BaseModel):
    column_id: uuid.UUID
    display_name: str
    inferred_type: str
    non_empty_count: int
    empty_count: int
    null_pct: float | None
    distinct_count: int
    unique_pct: float | None
    duplicate_values: int
    min_value: float | None
    max_value: float | None
    mean_value: float | None
    median_value: float | None
    sum_value: float | None
    earliest: datetime | None
    latest: datetime | None
    sample_values: list[Any]
    additional_statistics: dict[str, Any]


class QualityIndicator(BaseModel):
    code: str
    severity: str
    message: str
    count: int | None = None
    columns: list[str] = []


class WorksheetProfileRead(BaseModel):
    worksheet_id: uuid.UUID
    total_rows: int
    total_columns: int
    empty_rows: int
    empty_columns: int
    non_empty_cells: int
    missing_cells: int
    duplicate_rows: int
    completeness_pct: float | None
    formula_cells: int
    uncached_formula_cells: int
    error_cells: int
    is_truncated: bool
    quality_indicators: list[QualityIndicator]
    columns: list[ColumnProfileRead]
    profiled_at: datetime
    profile_version: int


class PreviewRow(BaseModel):
    row_number: int  # row number in the original sheet
    values: list[Any]


class PreviewRead(BaseModel):
    worksheet_id: uuid.UUID
    columns: list[ColumnRead]
    rows: list[PreviewRow]
    page: int
    page_size: int
    total_rows: int  # rows matching the search (or all data rows)
    total_pages: int
    search: str | None
    is_truncated: bool
