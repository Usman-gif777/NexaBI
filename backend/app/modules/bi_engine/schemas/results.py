from typing import Any, Literal

from pydantic import BaseModel

from app.modules.bi_engine.schemas.common import (
    AppliedFilters,
    Counts,
    FieldInfo,
    FormatType,
    Status,
    Trace,
    WarningItem,
)


class GroupRow(BaseModel):
    key: str | None  # label; None for the empty group
    is_empty: bool = False
    value: str | None
    display: str | None
    records: int
    records_with_value: int
    records_excluded: int


class AggregationResult(BaseModel):
    operation: str
    field: FieldInfo | None
    value: str | None
    display: str | None
    value_type: str
    status: Status
    counts: Counts
    groups: list[GroupRow] | None = None
    total_groups: int | None = None
    groups_truncated: bool = False
    warnings: list[WarningItem] = []
    trace: Trace


class MeasureValidation(BaseModel):
    valid: bool
    errors: list[str] = []
    referenced_fields: list[FieldInfo] = []
    result_type: str = "decimal"


class MeasurePreview(BaseModel):
    validation: MeasureValidation
    sample_rows: list[dict[str, Any]] = []  # real rows: row_number, inputs, result
    rows_evaluated: int = 0
    rows_with_result: int = 0
    rows_null_result: int = 0  # an operand was empty
    rows_division_by_zero: int = 0
    division_by_zero_rows: list[int] = []
    warnings: list[WarningItem] = []
    status: Status = "ok"


class PeriodValue(BaseModel):
    label: str
    start: str
    end: str
    value: str | None
    display: str | None
    records: int
    first_date: str | None
    last_date: str | None


class PeriodComparisonResult(BaseModel):
    comparison: str
    grain: str
    period_source: Literal["requested", "latest_in_data"]
    current: PeriodValue
    previous: PeriodValue
    difference: str | None
    difference_display: str | None
    percentage_change: str | None  # percent points, e.g. 25 = +25%
    percentage_change_display: str | None
    growth_rate: str | None  # fraction, e.g. 0.25
    status: Status
    message: str | None = None
    counts: Counts
    warnings: list[WarningItem] = []
    trace: Trace


class DateGroupRow(BaseModel):
    key: str
    label: str
    value: str | None
    display: str | None
    records: int
    records_with_value: int


class DateGroupResult(BaseModel):
    grain: str
    rows: list[DateGroupRow]
    total_groups: int
    groups_truncated: bool
    missing_dates: int
    first_date: str | None
    last_date: str | None
    status: Status
    counts: Counts
    warnings: list[WarningItem] = []
    trace: Trace


class KPIResult(BaseModel):
    name: str | None
    calculation_type: str
    value: str | None
    display: str | None
    format_type: FormatType
    status: Status
    message: str | None = None
    numerator: str | None = None
    denominator: str | None = None
    formula: str
    source_fields: list[FieldInfo]
    filters: AppliedFilters
    counts: Counts
    comparison: PeriodComparisonResult | None = None
    warnings: list[WarningItem] = []
    trace: Trace
