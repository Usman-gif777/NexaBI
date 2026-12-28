"""Phase 5 schemas: saved filter definitions, runtime selections, drill state, document save, validation."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.dashboard_engine.schemas.api import (
    DashboardRead,
    DashboardStatus,
    WidgetResultsRequest,
)
from app.modules.dashboard_engine.schemas.config import LayoutConfiguration, WidgetBody
from app.modules.dashboard_engine.schemas.selection import (
    AppliedFilterInfo,
    DrillInfo,
    DrillState,
    FilterDefinitionRead,
    FilterScope,
    FilterSelection,
    FilterType,
    FilterValue,
)

MAX_EVAL_WIDGETS = 60


def _clean(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Must not be blank.")
    return v


# ------------------------------------------------------------------ filter definitions -------
class FilterDefinitionBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    scope: FilterScope = "dashboard"
    page_id: uuid.UUID | None = None
    widget_id: uuid.UUID | None = None
    worksheet_id: uuid.UUID
    column_id: str = Field(min_length=1, max_length=64)
    filter_type: FilterType
    default_value: FilterValue | None = None

    _t = field_validator("title")(_clean)

    @model_validator(mode="after")
    def _scope(self) -> "FilterDefinitionBody":
        if self.scope == "dashboard" and (self.page_id or self.widget_id):
            raise ValueError("A dashboard-level filter cannot target a page or widget.")
        if self.scope == "page" and (self.page_id is None or self.widget_id):
            raise ValueError("A page-level filter needs a page_id (and no widget_id).")
        if self.scope == "widget" and self.widget_id is None:
            raise ValueError("A widget-level filter needs a widget_id.")
        return self


class DocFilter(FilterDefinitionBody):
    id: uuid.UUID


# ------------------------------------------------------------------ filter options ----------
class FilterOptionsRequest(BaseModel):
    worksheet_id: uuid.UUID
    column_id: str = Field(min_length=1, max_length=64)
    q: str | None = Field(default=None, max_length=100)
    mode: Literal["categories", "range"] = "categories"
    limit: int = Field(default=100, ge=1, le=200)


class FilterOption(BaseModel):
    value: str | None  # None = records where the field is empty
    label: str
    count: int


class FilterOptions(BaseModel):
    kind: Literal["categories", "numeric_range", "date_range"]
    column_name: str
    options: list[FilterOption] = []
    total_distinct: int | None = None
    truncated: bool = False
    min: str | None = None
    max: str | None = None
    message: str | None = None


# ------------------------------------------------------------------ evaluate ----------------
class EvalWidget(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID | None = None
    body: WidgetBody
    opts: WidgetResultsRequest | None = None


class EvaluateRequest(BaseModel):
    """Calculate widgets from an (unsaved) configuration with runtime filters/drill. Nothing is stored."""

    project_id: uuid.UUID
    widgets: list[EvalWidget] = Field(max_length=MAX_EVAL_WIDGETS)
    selections: list[FilterSelection] = Field(default_factory=list, max_length=40)
    drills: list[DrillState] = Field(default_factory=list, max_length=MAX_EVAL_WIDGETS)


# ------------------------------------------------------------------ document save -----------
class DocWidget(BaseModel):
    id: uuid.UUID
    body: WidgetBody

    @model_validator(mode="after")
    def _layout(self) -> "DocWidget":
        if self.body.layout_configuration is None:
            raise ValueError("Every widget needs a layout when the document is saved.")
        return self


class DocPage(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    widgets: list[DocWidget] = Field(default_factory=list, max_length=60)

    _n = field_validator("name")(_clean)


class DocumentSave(BaseModel):
    base_version: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    pages: list[DocPage] = Field(min_length=1, max_length=50)
    filters: list[DocFilter] = Field(default_factory=list, max_length=50)

    _n = field_validator("name")(_clean)


class LayoutItem(BaseModel):
    widget_id: uuid.UUID
    layout: LayoutConfiguration


class PageLayoutUpdate(BaseModel):
    items: list[LayoutItem] = Field(min_length=1, max_length=60)


# ------------------------------------------------------------------ validation / publish ----
class ValidationIssue(BaseModel):
    severity: Literal["error", "warning"]
    code: str
    message: str
    widget_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None
    filter_id: uuid.UUID | None = None


class ValidationReport(BaseModel):
    dashboard_id: uuid.UUID
    valid: bool
    status: DashboardStatus
    issues: list[ValidationIssue]


__all__ = [
    "AppliedFilterInfo", "DashboardRead", "DocFilter", "DocPage", "DocWidget", "DocumentSave", "DrillInfo",
    "DrillState", "EvalWidget", "EvaluateRequest", "FilterDefinitionBody", "FilterDefinitionRead",
    "FilterOption", "FilterOptions", "FilterOptionsRequest", "FilterScope", "FilterSelection", "FilterType",
    "FilterValue", "LayoutItem", "PageLayoutUpdate", "ValidationIssue", "ValidationReport",
]
