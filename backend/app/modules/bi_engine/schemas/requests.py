from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.bi_engine.schemas.common import (
    AggregationName,
    AggSpec,
    FieldRef,
    FilterGroup,
    FormatType,
    Grain,
)


class GroupBy(BaseModel):
    field: FieldRef
    date_grain: Grain | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    sort_by: Literal["key", "value"] = "key"
    sort_dir: Literal["asc", "desc"] = "asc"


class AggregateRequest(BaseModel):
    field: FieldRef | None = None
    aggregation: AggregationName
    filters: FilterGroup | None = None
    group_by: GroupBy | None = None


class MeasureBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    expression: str = Field(min_length=1, max_length=1000)
    format_type: FormatType = "number"

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank.")
        if "[" in v or "]" in v:
            raise ValueError("Name must not contain square brackets.")
        return v


class ExpressionRequest(BaseModel):
    expression: str = Field(min_length=1, max_length=1000)
    exclude_measure_id: str | None = None  # when editing: ignore this measure's own current definition
    name: str | None = None
    filters: FilterGroup | None = None


class DateGroupRequest(BaseModel):
    date_field: FieldRef
    grain: Grain
    value: AggSpec
    filters: FilterGroup | None = None
    limit: int = Field(default=500, ge=1, le=2000)


Comparison = Literal["previous_period", "year_over_year"]


class PeriodComparisonRequest(BaseModel):
    date_field: FieldRef
    grain: Literal["year", "quarter", "month", "week", "day"]
    comparison: Comparison = "previous_period"
    period: str | None = Field(default=None, max_length=20)  # 2024 / 2024-Q3 / 2024-09 / 2024-W37 / 2024-09-15
    value: AggSpec
    filters: FilterGroup | None = None


class AggregationKPI(BaseModel):
    type: Literal["aggregation"] = "aggregation"
    value: AggSpec
    filters: FilterGroup | None = None


class RatioKPI(BaseModel):
    type: Literal["ratio"] = "ratio"
    numerator: AggSpec
    denominator: AggSpec
    multiplier: float = 1  # e.g. 100 for a percentage
    filters: FilterGroup | None = None


class ComparisonKPI(BaseModel):
    type: Literal["comparison"] = "comparison"
    value: AggSpec
    date_field: FieldRef
    grain: Literal["year", "quarter", "month", "week", "day"]
    comparison: Comparison = "previous_period"
    period: str | None = None
    metric: Literal["current", "previous", "difference", "percentage_change", "growth_rate"] = "percentage_change"
    filters: FilterGroup | None = None


KPIConfig = Annotated[AggregationKPI | RatioKPI | ComparisonKPI, Field(discriminator="type")]


class KPIBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    format_type: FormatType = "number"
    configuration: KPIConfig

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank.")
        return v


class KPIPreviewRequest(BaseModel):
    format_type: FormatType = "number"
    configuration: KPIConfig


__all__ = [
    "AggregateRequest", "AggregationKPI", "AggregationName", "ComparisonKPI", "DateGroupRequest",
    "ExpressionRequest", "GroupBy", "KPIBody", "KPIConfig", "KPIPreviewRequest", "MeasureBody",
    "PeriodComparisonRequest", "RatioKPI",
]
