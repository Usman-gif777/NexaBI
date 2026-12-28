"""Request/response schemas for exports. Everything the client may choose is a closed enum or a bounded number."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ExportFormat = Literal["pdf", "png", "pptx", "xlsx", "csv"]
ExportScope = Literal["dashboard", "pages", "widget"]
ReportLayout = Literal["executive", "standard", "compact"]
Orientation = Literal["landscape", "portrait"]
Paper = Literal["a4", "letter"]
Theme = Literal["light", "dark"]
CsvData = Literal["displayed", "underlying"]

MAX_PAGES_PER_EXPORT = 20
MAX_WIDGETS_PER_EXPORT = 60


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: ExportFormat
    scope: ExportScope = "dashboard"
    page_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_PAGES_PER_EXPORT)
    widget_id: uuid.UUID | None = None
    # the dashboard version the person saw/saved; a mismatch is refused, never silently exported
    expected_version: int | None = Field(default=None, ge=1)
    theme: Theme = "light"
    # PDF
    layout: ReportLayout = "standard"
    orientation: Orientation = "landscape"
    paper: Paper = "a4"
    # PNG
    scale: Literal[1, 2, 3] = 2
    # PPTX
    include_title_slide: bool = True
    include_summary_slide: bool = True
    # CSV
    csv_data: CsvData = "displayed"

    @model_validator(mode="after")
    def _scope(self) -> "ExportRequest":
        if self.scope == "pages" and not self.page_ids:
            raise ValueError("Choose at least one page.")
        if self.scope == "widget" and self.widget_id is None:
            raise ValueError("Choose a widget.")
        if self.format == "csv" and self.scope != "widget":
            raise ValueError("CSV exports one widget's data: choose a widget.")
        return self


ExportStatus = Literal["completed", "failed"]


class ExportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dashboard_id: uuid.UUID
    format: ExportFormat
    status: ExportStatus
    filename: str | None
    size_bytes: int | None
    content_type: str | None
    dashboard_version: int
    scope_label: str
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    expires_at: datetime
    duration_ms: int | None = None
    download_url: str | None = None
