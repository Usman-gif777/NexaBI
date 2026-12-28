"""What the model is asked to produce for dashboard generation/editing: aliases only, never ids.

These schemas describe an UNTRUSTED proposal. Nothing here is stored or executed; `spec_resolver` turns each
widget into the existing `WidgetBody` after checking every alias against the server-built workbook context.
Widgets are kept as raw dicts at this level and validated one by one, so one bad widget is reported without
discarding the rest.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.bi_engine.schemas.common import AggregationName, Grain
from app.modules.dashboard_engine.schemas.config import Visualization


class Loose(BaseModel):
    model_config = ConfigDict(extra="ignore")


class AIMeasure(Loose):
    field: str | None = Field(default=None, max_length=20)  # column alias; null only for COUNT
    aggregation: AggregationName
    label: str | None = Field(default=None, max_length=80)


class AIKpi(Loose):
    """A KPI is either an existing saved KPI (alias) or a new definition that the BI engine will validate.
    Ratios must name numerator and denominator explicitly; the model may not invent formulas."""

    calculation: Literal["aggregation", "ratio"] = "aggregation"
    existing_kpi: str | None = Field(default=None, max_length=20)
    field: str | None = Field(default=None, max_length=20)
    aggregation: AggregationName | None = None
    numerator_field: str | None = Field(default=None, max_length=20)
    numerator_aggregation: AggregationName | None = None
    denominator_field: str | None = Field(default=None, max_length=20)
    denominator_aggregation: AggregationName | None = None
    multiplier: Literal[1, 100] = 1
    format: Literal["number", "currency", "percentage"] = "number"


class AINumberFormat(Loose):
    style: Literal["auto", "number", "currency", "percent"] = "auto"
    decimals: int | None = Field(default=None, ge=0, le=6)
    currency: str | None = Field(default=None, max_length=3)


class AIWidget(Loose):
    widget_type: Visualization
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=500)
    worksheet: str | None = Field(default=None, max_length=20)
    dimension: str | None = Field(default=None, max_length=20)
    date_grain: Grain | None = None
    measures: list[AIMeasure] = Field(default_factory=list, max_length=4)
    kpi: AIKpi | None = None
    columns: list[str] = Field(default_factory=list, max_length=30)  # table of records
    sort_by: Literal["key", "value"] = "key"
    sort_dir: Literal["asc", "desc"] = "asc"
    limit: int = Field(default=20, ge=1, le=1000)
    number_format: AINumberFormat | None = None


class AIFilter(Loose):
    title: str = Field(min_length=1, max_length=120)
    worksheet: str = Field(max_length=20)
    column: str = Field(max_length=20)
    filter_type: Literal["select", "multi_select", "text", "date_range", "numeric_range"] = "multi_select"


class AIPage(Loose):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    widgets: list[dict[str, Any]] = Field(default_factory=list, max_length=12)


class DashboardGenerationSpec(Loose):
    title: str = Field(default="AI dashboard", max_length=120)
    description: str = Field(default="", max_length=1000)
    worksheets: list[str] = Field(default_factory=list, max_length=6)
    pages: list[AIPage] = Field(default_factory=list, max_length=5)
    filters: list[dict[str, Any]] = Field(default_factory=list, max_length=6)
    clarification_required: bool = False
    clarification_questions: list[str] = Field(default_factory=list, max_length=4)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    warnings: list[str] = Field(default_factory=list, max_length=10)
    unsupported: list[str] = Field(default_factory=list, max_length=6)  # things asked for that cannot be built


# --------------------------------------------------------------------------- editing (6C)
EditAction = Literal[
    "add_widget", "remove_widget", "change_visualization", "rename_widget", "set_sorting", "set_limit",
    "add_filter", "add_page", "rename_page", "remove_page", "move_widget",
]


class AIChange(Loose):
    action: EditAction
    widget: str | None = Field(default=None, max_length=20)  # existing widget alias (D1, D2...)
    page: str | None = Field(default=None, max_length=20)  # existing page alias (P1...)
    new_widget: dict[str, Any] | None = None  # for add_widget: an AIWidget-shaped dict
    visualization: Visualization | None = None
    title: str | None = Field(default=None, max_length=160)
    sort_by: Literal["key", "value"] | None = None
    sort_dir: Literal["asc", "desc"] | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)
    filter: dict[str, Any] | None = None
    reason: str = Field(default="", max_length=300)


class DashboardEditSpec(Loose):
    changes: list[dict[str, Any]] = Field(default_factory=list, max_length=12)
    clarification_required: bool = False
    clarification_questions: list[str] = Field(default_factory=list, max_length=4)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    unsupported: list[str] = Field(default_factory=list, max_length=6)
