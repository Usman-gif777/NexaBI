from datetime import datetime
from typing import Any, Literal, Union

from pydantic import BaseModel, Field

Grain = Literal["year", "quarter", "month", "week", "day", "month_name", "year_month"]
FormatType = Literal["number", "currency", "percentage"]
Status = Literal["ok", "warning", "no_data", "undefined"]
AggregationName = Literal[
    "sum", "count", "count_distinct", "distinct_count", "avg", "average", "min", "max", "median", "count_non_empty"
]
FilterOperator = Literal[
    "equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with", "is_empty", "is_not_empty",
    "gt", "gte", "lt", "lte", "between", "before", "after", "is_true", "is_false",
]


class FieldRef(BaseModel):
    kind: Literal["column", "measure"] = "column"
    id: str = Field(min_length=1, max_length=64)


class FilterCondition(BaseModel):
    field: FieldRef
    operator: FilterOperator
    value: str | int | float | bool | None = None
    value_to: str | int | float | bool | None = None
    case_sensitive: bool = False


class FilterGroup(BaseModel):
    logic: Literal["and", "or"] = "and"
    conditions: list[Union[FilterCondition, "FilterGroup"]] = Field(min_length=1, max_length=20)


FilterGroup.model_rebuild()


class AggSpec(BaseModel):
    field: FieldRef | None = None
    aggregation: AggregationName


class WarningItem(BaseModel):
    code: str
    message: str


class FieldInfo(BaseModel):
    id: str
    name: str
    kind: Literal["column", "measure"]
    type: str
    position: int | None = None
    unit: str | None = None


class Counts(BaseModel):
    total_records: int
    records_in_scope: int
    filtered_out: int
    records_with_value: int
    records_excluded: int  # in scope but empty/undefined for the field


class AppliedFilters(BaseModel):
    count: int = 0
    description: str | None = None
    structured: dict[str, Any] | None = None


class Trace(BaseModel):
    engine_version: str
    calculated_at: datetime
    worksheet_id: str
    worksheet_name: str
    data_source_filename: str | None = None
    data_version: dict[str, Any]
    formula: str
    definition: dict[str, Any]
    source_fields: list[FieldInfo]
    filters: AppliedFilters
    rounding: str = "Reported values: round half-up to 6 decimals; display: 2 decimals (counts 0)."
