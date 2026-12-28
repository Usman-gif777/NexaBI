"""Validated, declarative dashboard configuration.

Nothing here is executable: no scripts, formatter functions or raw ECharts options are accepted.
`source_definition` says WHAT to calculate (it references Phase 3 definitions); `WidgetConfiguration`
only says HOW to present it.
"""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.bi_engine.schemas.common import (
    AggregationName,
    FieldRef,
    FilterGroup,
    Grain,
)

Visualization = Literal[
    "kpi", "bar", "horizontal_bar", "line", "area", "pie", "donut", "scatter", "table"
]
WidgetType = Literal["kpi", "chart", "table"]
LayoutPresetName = Literal["standard", "compact"]
GRID_COLUMNS = 12

CHART_VISUALIZATIONS: tuple[str, ...] = (
    "bar", "horizontal_bar", "line", "area", "pie", "donut", "scatter",
)
MAX_SERIES = 4
MAX_TABLE_COLUMNS = 30
MAX_DRILL_LEVELS = 4
NUMBER_STYLES = ("auto", "number", "currency", "percent")


def widget_type_for(visualization: str) -> WidgetType:
    if visualization == "kpi":
        return "kpi"
    if visualization == "table":
        return "table"
    return "chart"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MeasureSpec(Strict):
    field: FieldRef | None = None  # None only for COUNT (records)
    aggregation: AggregationName
    label: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def _field_needed(self) -> "MeasureSpec":
        if self.field is None and self.aggregation != "count":
            raise ValueError("A field is required for every aggregation except COUNT.")
        return self


class KPISource(Strict):
    type: Literal["kpi"] = "kpi"
    kpi_id: uuid.UUID
    filters: FilterGroup | None = None  # reserved; dashboard filters are merged at query time


class AggregationSource(Strict):
    type: Literal["aggregation"] = "aggregation"
    measures: list[MeasureSpec] = Field(min_length=1, max_length=MAX_SERIES)
    dimension: FieldRef | None = None
    date_grain: Grain | None = None
    filters: FilterGroup | None = None
    sort_by: Literal["key", "value"] = "key"
    sort_dir: Literal["asc", "desc"] = "asc"
    limit: int = Field(default=20, ge=1, le=1000)
    # User-configured drill hierarchy: levels are [dimension, *drill_path]. Never inferred from names.
    drill_path: list[FieldRef] = Field(default_factory=list, max_length=MAX_DRILL_LEVELS - 1)

    @model_validator(mode="after")
    def _drill(self) -> "AggregationSource":
        if self.drill_path:
            if self.dimension is None:
                raise ValueError("A drill path needs a starting dimension.")
            ids = [self.dimension.id, *[f.id for f in self.drill_path]]
            if len(set(ids)) != len(ids):
                raise ValueError("A drill path cannot repeat a field.")
            if any(f.kind != "column" for f in self.drill_path):
                raise ValueError("Drill levels must be worksheet columns.")
            if self.date_grain is not None:
                raise ValueError("Drill-down is not available on a time series (date grain).")
        return self


class RecordsSource(Strict):
    type: Literal["records"] = "records"
    column_ids: list[str] = Field(min_length=1, max_length=MAX_TABLE_COLUMNS)


SourceDefinition = Annotated[
    KPISource | AggregationSource | RecordsSource, Field(discriminator="type")
]


class NumberFormat(Strict):
    """Display formatting only; applied server-side to the engine's exact value (never the frontend)."""

    style: Literal["auto", "number", "currency", "percent"] = "auto"
    decimals: int | None = Field(default=None, ge=0, le=6)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    thousands: bool = True

    @model_validator(mode="after")
    def _currency(self) -> "NumberFormat":
        if self.style == "currency" and not self.currency:
            raise ValueError("Choose a currency code (for example USD) for currency formatting.")
        if self.style != "currency" and self.currency:
            self.currency = None
        return self


class WidgetConfiguration(Strict):
    number_format: NumberFormat = Field(default_factory=NumberFormat)
    show_legend: bool = True
    show_labels: bool = False
    show_tooltip: bool = True
    smooth: bool = False
    x_axis_title: str | None = Field(default=None, max_length=80)
    y_axis_title: str | None = Field(default=None, max_length=80)
    table_page_size: int = Field(default=10, ge=5, le=100)

    @field_validator("x_axis_title", "y_axis_title")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        v = v.strip() if v else v
        return v or None


class LayoutConfiguration(Strict):
    x: int = Field(ge=0, le=GRID_COLUMNS - 1)
    y: int = Field(ge=0, le=10_000)
    w: int = Field(ge=1, le=GRID_COLUMNS)
    h: int = Field(ge=1, le=12)
    min_w: int = Field(default=2, ge=1, le=GRID_COLUMNS)
    min_h: int = Field(default=2, ge=1, le=12)

    @model_validator(mode="after")
    def _fits(self) -> "LayoutConfiguration":
        # Older (Phase 4) layouts carry no minimum; default it so they stay valid.
        if "min_w" not in self.model_fields_set:
            self.min_w = min(self.min_w, self.w)
        if "min_h" not in self.model_fields_set:
            self.min_h = min(self.min_h, self.h)
        if self.w < self.min_w or self.h < self.min_h:
            raise ValueError("A widget cannot be smaller than its minimum size (min_w / min_h).")
        if self.x + self.w > GRID_COLUMNS:
            raise ValueError(f"A widget must fit the {GRID_COLUMNS}-column grid (x + w <= {GRID_COLUMNS}).")
        return self


class WidgetBody(Strict):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)
    visualization_type: Visualization
    source_worksheet_id: uuid.UUID | None = None  # derived from the KPI for KPI widgets
    source_definition: SourceDefinition
    configuration: WidgetConfiguration = Field(default_factory=WidgetConfiguration)
    layout_configuration: LayoutConfiguration | None = None  # None: placed automatically

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title must not be blank.")
        return v

    @model_validator(mode="after")
    def _shape(self) -> "WidgetBody":
        viz, src = self.visualization_type, self.source_definition
        if viz == "kpi" and not isinstance(src, KPISource):
            raise ValueError("A KPI card must use a saved KPI (source_definition.type = 'kpi').")
        if viz != "kpi" and isinstance(src, KPISource):
            raise ValueError("A saved KPI can only be shown as a KPI card.")
        if viz == "table" and isinstance(src, AggregationSource) and src.dimension is None:
            raise ValueError("A summary table needs a dimension to group by.")
        if viz != "table" and isinstance(src, RecordsSource):
            raise ValueError("Raw records can only be shown in a table.")
        if viz in CHART_VISUALIZATIONS:
            assert isinstance(src, AggregationSource)
            if src.dimension is None:
                raise ValueError("A chart needs a dimension.")
            if viz in ("pie", "donut") and len(src.measures) != 1:
                raise ValueError("Pie and donut charts show exactly one measure.")
            if viz == "scatter" and len(src.measures) != 2:
                raise ValueError("A scatter chart compares exactly two measures.")
        return self


class WidgetPatch(WidgetBody):
    pass
