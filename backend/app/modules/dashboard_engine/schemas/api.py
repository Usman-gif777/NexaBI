import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.bi_engine.schemas.common import Counts, FieldRef, Trace, WarningItem
from app.modules.dashboard_engine.schemas.config import (
    LayoutConfiguration,
    LayoutPresetName,
    MeasureSpec,
    SourceDefinition,
    Visualization,
    WidgetBody,
    WidgetConfiguration,
)
from app.modules.dashboard_engine.schemas.selection import (
    AppliedFilterInfo,
    DrillInfo,
    DrillState,
    FilterDefinitionRead,
    FilterSelection,
)

DashboardStatus = Literal["draft", "published"]
Purpose = Literal[
    "single_metric",
    "compare_categories",
    "change_over_time",
    "proportions",
    "compare_measures",
    "detailed_records",
]


def _clean(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Must not be blank.")
    return v


# ------------------------------------------------------------------ CRUD ---------------------
class DashboardCreate(BaseModel):
    project_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    status: DashboardStatus = "draft"

    _n = field_validator("name")(_clean)


class DashboardUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    status: DashboardStatus = "draft"

    _n = field_validator("name")(_clean)


class PageBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)

    _n = field_validator("name")(_clean)


class PageReorder(BaseModel):
    page_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class WidgetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dashboard_page_id: uuid.UUID
    title: str
    description: str
    widget_type: str
    visualization_type: str
    configuration: WidgetConfiguration
    layout_configuration: LayoutConfiguration
    source_worksheet_id: uuid.UUID | None
    source_definition: SourceDefinition
    position: int
    created_at: datetime
    updated_at: datetime


class PageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dashboard_id: uuid.UUID
    name: str
    description: str
    position: int
    created_at: datetime
    updated_at: datetime
    widgets: list[WidgetRead] = []


class DashboardSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    name: str
    description: str
    status: DashboardStatus
    page_count: int
    widget_count: int
    created_at: datetime
    updated_at: datetime
    last_refreshed_at: datetime | None
    # The caller's role; filled in by the list route only (the dashboard page asks /dashboards/{id}/access).
    my_role: Literal["owner", "editor", "viewer"] | None = None


class DashboardList(BaseModel):
    items: list[DashboardSummary]
    total: int
    page: int
    page_size: int


class DashboardRead(DashboardSummary):
    config_version: int
    last_generated_at: datetime | None
    generation_config: dict[str, Any] | None
    pages: list[PageRead]
    filters: list[FilterDefinitionRead] = []


class DashboardConfiguration(BaseModel):
    """Retrieve generated dashboard configuration."""

    dashboard_id: uuid.UUID
    config_version: int
    last_generated_at: datetime | None
    generation_config: dict[str, Any] | None
    pages: list[PageRead]
    filters: list[FilterDefinitionRead] = []


# ------------------------------------------------------------ recommendations --------------
class RecommendationRequest(BaseModel):
    worksheet_id: uuid.UUID
    purpose: Purpose
    dimension: FieldRef | None = None
    measures: list[MeasureSpec] = Field(default_factory=list, max_length=4)


class VisualizationOption(BaseModel):
    visualization: Visualization
    recommended: bool
    valid: bool
    reason: str
    warnings: list[str] = []


class RecommendationResponse(BaseModel):
    purpose: Purpose
    recommended: Visualization | None
    options: list[VisualizationOption]
    dimension_type: str | None = None
    category_count: int | None = None
    default_date_grain: str | None = None


# ------------------------------------------------------------------ generation -------------
class ChartPlanItem(BaseModel):
    """One approved chart (wizard step 5). Everything is explicit; nothing is guessed server-side."""

    visualization: Visualization
    purpose: Purpose | None = None
    title: str | None = Field(default=None, max_length=160)
    dimension: FieldRef | None = None
    measures: list[MeasureSpec] = Field(default_factory=list, max_length=4)
    date_grain: str | None = None
    sort_by: Literal["key", "value"] | None = None
    sort_dir: Literal["asc", "desc"] | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)
    reason: str | None = Field(default=None, max_length=500)


class GenerateRequest(BaseModel):
    project_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    worksheet_id: uuid.UUID
    kpi_ids: list[uuid.UUID] = Field(default_factory=list, max_length=12)
    dimensions: list[FieldRef] = Field(default_factory=list, max_length=12)
    measures: list[MeasureSpec] = Field(default_factory=list, max_length=12)
    charts: list[ChartPlanItem] | None = None  # None: planned by the recommendation rules
    layout_preset: LayoutPresetName = "standard"

    _n = field_validator("name")(_clean)


class WidgetPreviewRequest(BaseModel):
    """Calculate a not-yet-saved widget (wizard previews). Nothing is stored."""

    project_id: uuid.UUID
    widget: WidgetBody


class PlannedWidget(BaseModel):
    body: WidgetBody
    reason: str | None = None


class PlannedPage(BaseModel):
    name: str
    description: str = ""
    widgets: list[PlannedWidget]


class DashboardPlan(BaseModel):
    name: str
    description: str
    worksheet_id: uuid.UUID
    layout_preset: LayoutPresetName
    pages: list[PlannedPage]
    warnings: list[str] = []


# ------------------------------------------------------------------ results ----------------
WidgetStatus = Literal["ok", "warning", "no_data", "undefined", "error", "unavailable"]


class DashboardFilter(BaseModel):
    """A click-to-filter selection. Applies only to widgets reading the same worksheet."""

    worksheet_id: uuid.UUID
    field: FieldRef
    value: str | None = None  # None = records where the field is empty
    source_widget_id: uuid.UUID | None = None  # the widget the selection came from is not filtered


class ResultsRequest(BaseModel):
    page_id: uuid.UUID | None = None
    filter: DashboardFilter | None = None
    selections: list[FilterSelection] = Field(default_factory=list, max_length=40)
    drills: list[DrillState] = Field(default_factory=list, max_length=60)


class WidgetResultsRequest(BaseModel):
    filter: DashboardFilter | None = None
    selections: list[FilterSelection] = Field(default_factory=list, max_length=40)
    drill: DrillState | None = None
    table_page: int = Field(default=1, ge=1)
    table_page_size: int | None = Field(default=None, ge=5, le=100)
    table_sort: str | None = Field(default=None, max_length=64)  # column key
    table_sort_dir: Literal["asc", "desc"] = "asc"


class KPIPayload(BaseModel):
    name: str | None
    calculation_type: str
    value: str | None
    display: str | None
    format_type: str
    status: str
    message: str | None = None
    numerator: str | None = None
    denominator: str | None = None
    comparison: dict[str, Any] | None = None  # current/previous/difference/percentage_change as reported by Phase 3


class SeriesPayload(BaseModel):
    name: str
    values: list[str | None]
    displays: list[str | None]


class ChartPayload(BaseModel):
    dimension_id: str
    dimension_name: str
    dimension_type: str
    date_grain: str | None = None
    categories: list[str | None]  # None = records where the dimension is empty
    series: list[SeriesPayload]
    shown_categories: int
    total_categories: int
    truncated: bool
    filterable: bool  # category selection can become a dashboard filter


class PointPayload(BaseModel):
    label: str | None
    x: str | None
    y: str | None
    x_display: str | None
    y_display: str | None


class ScatterPayload(BaseModel):
    dimension_name: str
    x_name: str
    y_name: str
    points: list[PointPayload]
    shown_points: int
    total_points: int
    truncated: bool
    filterable: bool = False


class TableColumn(BaseModel):
    key: str
    label: str
    numeric: bool = False


class TablePayload(BaseModel):
    mode: Literal["summary", "records"]
    columns: list[TableColumn]
    rows: list[list[str | None]]
    page: int
    page_size: int
    total_rows: int
    sort: str | None = None
    sort_dir: Literal["asc", "desc"] = "asc"
    truncated: bool = False


class CalculationDetail(BaseModel):
    label: str
    formula: str
    status: str
    counts: Counts | None = None
    warnings: list[WarningItem] = []
    trace: Trace | None = None


class AppliedDashboardFilter(BaseModel):
    applied: bool
    description: str | None = None
    reason: str | None = None


class SourceInfo(BaseModel):
    worksheet_id: uuid.UUID | None
    worksheet_name: str | None = None
    data_source_filename: str | None = None
    available: bool
    reason: str | None = None


class WidgetResult(BaseModel):
    widget_id: uuid.UUID
    title: str
    visualization_type: str
    status: WidgetStatus
    message: str | None = None
    source: SourceInfo
    kpi: KPIPayload | None = None
    chart: ChartPayload | None = None
    scatter: ScatterPayload | None = None
    table: TablePayload | None = None
    calculations: list[CalculationDetail] = []
    warnings: list[WarningItem] = []
    dashboard_filter: AppliedDashboardFilter | None = None
    applied_filters: list[AppliedFilterInfo] = []
    drill: DrillInfo | None = None
    calculated_at: datetime


class DashboardWarning(BaseModel):
    widget_id: uuid.UUID
    widget_title: str
    severity: Literal["warning", "error"]
    code: str
    message: str


class DashboardResults(BaseModel):
    dashboard_id: uuid.UUID
    page_id: uuid.UUID | None
    widgets: list[WidgetResult]
    warnings: list[DashboardWarning]
    filter: DashboardFilter | None = None
    calculated_at: datetime
    refreshed_at: datetime | None = None
    summary: dict[str, int]  # status -> widget count


class WidgetTrace(BaseModel):
    widget_id: uuid.UUID
    title: str
    visualization_type: str
    source: SourceInfo
    source_definition: SourceDefinition
    calculations: list[CalculationDetail]
    warnings: list[WarningItem]
    status: WidgetStatus
    calculated_at: datetime
