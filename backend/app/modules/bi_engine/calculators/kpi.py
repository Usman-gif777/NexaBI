from decimal import Decimal

from app.modules.bi_engine.aggregations import compute
from app.modules.bi_engine.aggregations.operations import to_text
from app.modules.bi_engine.calculators.aggregation import (
    COUNT_OPS,
    display_for,
    formula_text,
    resolve_spec,
)
from app.modules.bi_engine.calculators.common import (
    as_decimal,
    build_trace,
    collect_warnings,
    counts_for,
)
from app.modules.bi_engine.calculators.periods import compare_periods
from app.modules.bi_engine.dataset import Dataset
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.filters import apply_filters
from app.modules.bi_engine.precision import (
    CTX,
    ZERO,
    dec_str,
    format_display,
    parse_decimal,
    round_result,
)
from app.modules.bi_engine.schemas.common import WarningItem
from app.modules.bi_engine.schemas.requests import (
    AggregationKPI,
    ComparisonKPI,
    PeriodComparisonRequest,
    RatioKPI,
)
from app.modules.bi_engine.schemas.results import KPIResult


def _agg(ds: Dataset, spec, mask, matched):
    op, col = resolve_spec(ds, spec)
    values = [col.values[i] for i, k in enumerate(mask) if k] if col else []
    return op, col, compute(op, values, matched, col.type if col else None)


def calculate_kpi(ds: Dataset, name: str | None, format_type: str, config) -> KPIResult:
    definition = {"format_type": format_type, "configuration": config.model_dump(mode="json")}
    if isinstance(config, AggregationKPI):
        op, col, a = _agg(ds, config.value, *_scope(ds, config.filters))
        outcome = apply_filters(ds, config.filters)
        used = [c for c in (col,) if c]
        formula = formula_text(op, col)
        if outcome.applied.description:
            formula += f" WHERE {outcome.applied.description}"
        warnings = collect_warnings(ds, used)
        no_data = a.value is None and op not in COUNT_OPS
        if no_data:
            warnings.append(WarningItem(code="no_values", message="No non-empty values to aggregate; the KPI is empty, not zero."))
        return KPIResult(
            name=name, calculation_type="aggregation", value=to_text(a.value),
            display=display_for(a.value, op, format_type), format_type=format_type,  # type: ignore[arg-type]
            status="no_data" if no_data else ("warning" if warnings else "ok"),
            formula=formula, source_fields=[c.info() for c in used], filters=outcome.applied,
            counts=counts_for(ds, outcome.matched, a.with_value if col else None), warnings=warnings,
            trace=build_trace(ds, formula, definition, used, outcome.applied),
        )

    if isinstance(config, RatioKPI):
        outcome = apply_filters(ds, config.filters)
        mult = parse_decimal(config.multiplier)
        if mult is None:
            raise CalculationError("The multiplier must be a finite number.")
        n_op, n_col, n = _agg(ds, config.numerator, outcome.mask, outcome.matched)
        d_op, d_col, d = _agg(ds, config.denominator, outcome.mask, outcome.matched)
        used = [c for c in (n_col, d_col) if c]
        num, den = as_decimal(n.value), as_decimal(d.value)
        formula = f"{formula_text(n_op, n_col)} / {formula_text(d_op, d_col)}" + (f" x {dec_str(mult)}" if mult != 1 else "")
        if outcome.applied.description:
            formula += f" WHERE {outcome.applied.description}"
        warnings = collect_warnings(ds, used)
        status, message, value = "ok", None, None
        if num is None or den is None:
            status, message = "no_data", "The numerator or denominator has no values, so the ratio is undefined."
        elif den == ZERO:
            status, message = "undefined", "The denominator is zero, so the ratio is undefined (not zero)."
        else:
            value = round_result(CTX.multiply(CTX.divide(num, den), mult))
            status = "warning" if warnings else "ok"
        with_all = sum(
            1 for i, k in enumerate(outcome.mask)
            if k and all(c.values[i] is not None for c in used)
        )
        return KPIResult(
            name=name, calculation_type="ratio", value=dec_str(value) if value is not None else None,
            display=format_display(value, format_type) if value is not None else None,
            format_type=format_type, status=status, message=message,  # type: ignore[arg-type]
            numerator=to_text(n.value), denominator=to_text(d.value), formula=formula,
            source_fields=[c.info() for c in used], filters=outcome.applied,
            counts=counts_for(ds, outcome.matched, with_all if used else None), warnings=warnings,
            trace=build_trace(ds, formula, definition, used, outcome.applied),
        )

    assert isinstance(config, ComparisonKPI)
    req = PeriodComparisonRequest(date_field=config.date_field, grain=config.grain, comparison=config.comparison,
                                  period=config.period, value=config.value, filters=config.filters)
    cmp, raw = compare_periods(ds, req)
    metric = config.metric
    raw_value = raw[metric]
    pct_metric = metric in ("percentage_change", "growth_rate")
    if metric == "growth_rate" and raw_value is not None:
        display = format_display(CTX.multiply(raw_value, Decimal(100)), "percentage")
    elif pct_metric:
        display = format_display(raw_value, "percentage") if raw_value is not None else None
    else:
        op = resolve_spec(ds, config.value)[0]
        display = format_display(raw_value, format_type, integer=op in COUNT_OPS) if raw_value is not None else None
    kpi_status = cmp.status
    if metric in ("current", "previous") and raw_value is not None and cmp.status in ("no_data", "undefined"):
        kpi_status = "warning" if cmp.warnings else "ok"
    return KPIResult(
        name=name, calculation_type="comparison", value=dec_str(raw_value) if raw_value is not None else None,
        display=display, format_type="percentage" if pct_metric else format_type,  # type: ignore[arg-type]
        status=kpi_status, message=cmp.message,  # type: ignore[arg-type]
        numerator=cmp.current.value, denominator=cmp.previous.value,
        formula=f"{metric.replace('_', ' ')}: {cmp.trace.formula}",
        source_fields=cmp.trace.source_fields, filters=cmp.trace.filters, counts=cmp.counts, comparison=cmp,
        warnings=cmp.warnings, trace=cmp.trace.model_copy(update={"definition": definition}),
    )


def _scope(ds: Dataset, filters):
    outcome = apply_filters(ds, filters)
    return outcome.mask, outcome.matched
