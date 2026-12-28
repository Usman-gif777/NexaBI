"""Structural validation of calculation definitions against a (possibly zero-row) dataset."""

from datetime import date

from app.modules.bi_engine.calculators.aggregation import resolve_spec
from app.modules.bi_engine.calculators.dates import (
    comparison_start,
    parse_period,
    period_start,
)
from app.modules.bi_engine.dataset import Dataset
from app.modules.bi_engine.exceptions import CalculationError, UnsupportedFieldError
from app.modules.bi_engine.filters import apply_filters
from app.modules.bi_engine.precision import parse_decimal
from app.modules.bi_engine.schemas.requests import (
    AggregateRequest,
    AggregationKPI,
    ComparisonKPI,
    RatioKPI,
)
from app.modules.bi_engine.types import DATE_TYPES


def validate_aggregate(ds: Dataset, req: AggregateRequest) -> None:
    from app.modules.bi_engine.aggregations import normalize, validate_field

    op = normalize(req.aggregation)
    col = ds.field(req.field) if req.field else None
    validate_field(op, col.type if col else None, col.name if col else None)
    apply_filters(ds, req.filters)


def validate_kpi(ds: Dataset, config: AggregationKPI | RatioKPI | ComparisonKPI) -> None:
    apply_filters(ds, config.filters)
    if isinstance(config, AggregationKPI):
        resolve_spec(ds, config.value)
    elif isinstance(config, RatioKPI):
        resolve_spec(ds, config.numerator)
        resolve_spec(ds, config.denominator)
        if parse_decimal(config.multiplier) is None:
            raise CalculationError("The multiplier must be a finite number.")
    else:
        resolve_spec(ds, config.value)
        date_col = ds.field(config.date_field)
        if date_col.kind != "column" or date_col.type not in DATE_TYPES:
            raise UnsupportedFieldError(
                f"'{date_col.name}' has type '{date_col.type}'. Select a date or datetime column for the comparison."
            )
        start = parse_period(config.grain, config.period) if config.period else period_start(date(2000, 6, 15), config.grain)
        comparison_start(start, config.grain, config.comparison)
