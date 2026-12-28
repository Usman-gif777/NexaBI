"""Date-based calculations: grouping by grain and period-over-period comparison."""

from datetime import date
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
from app.modules.bi_engine.calculators.dates import (
    comparison_start,
    day_of,
    parse_period,
    period_end,
    period_key,
    period_start,
)
from app.modules.bi_engine.dataset import ColumnData, Dataset
from app.modules.bi_engine.exceptions import CalculationError, UnsupportedFieldError
from app.modules.bi_engine.filters import apply_filters
from app.modules.bi_engine.precision import (
    CTX,
    ZERO,
    dec_str,
    format_display,
    round_result,
)
from app.modules.bi_engine.schemas.common import WarningItem
from app.modules.bi_engine.schemas.requests import (
    DateGroupRequest,
    PeriodComparisonRequest,
)
from app.modules.bi_engine.schemas.results import (
    DateGroupResult,
    DateGroupRow,
    PeriodComparisonResult,
    PeriodValue,
)
from app.modules.bi_engine.types import DATE_TYPES


def _date_column(ds: Dataset, ref) -> ColumnData:
    col = ds.field(ref)
    if col.kind != "column" or col.type not in DATE_TYPES:
        raise UnsupportedFieldError(
            f"'{col.name}' has type '{col.type}'. A date or datetime column must be selected explicitly."
        )
    return col


def date_groups(ds: Dataset, req: DateGroupRequest) -> DateGroupResult:
    dcol = _date_column(ds, req.date_field)
    op, vcol = resolve_spec(ds, req.value)
    outcome = apply_filters(ds, req.filters)
    groups: dict[tuple, dict] = {}
    missing = 0
    first = last = None
    for i, keep in enumerate(outcome.mask):
        if not keep:
            continue
        raw = dcol.values[i]
        if raw is None:
            missing += 1
            continue
        d = day_of(raw)
        first = d if first is None or d < first else first
        last = d if last is None or d > last else last
        k, label = period_key(d, req.grain)
        g = groups.setdefault(k, {"label": label, "vals": [], "n": 0})
        g["n"] += 1
        if vcol is not None:
            g["vals"].append(vcol.values[i])
    keys = sorted(groups)
    rows = []
    for k in keys[: req.limit]:
        g = groups[k]
        a = compute(op, g["vals"], g["n"], vcol.type if vcol else None)
        rows.append(DateGroupRow(key=g["label"], label=g["label"], value=to_text(a.value),
                                 display=display_for(a.value, op), records=g["n"], records_with_value=a.with_value))
    used = [c for c in (dcol, vcol) if c]
    warnings = collect_warnings(ds, used)
    if missing:
        warnings.append(WarningItem(code="missing_dates", message=f"{missing} record(s) have no date in '{dcol.name}' and are not in any period."))
    if len(keys) > req.limit:
        warnings.append(WarningItem(code="groups_truncated", message=f"Only the first {req.limit} of {len(keys)} periods are shown."))
    in_scope = outcome.matched - missing
    formula = f"{formula_text(op, vcol)} BY {req.grain.upper()}({dcol.name})"
    if outcome.applied.description:
        formula += f" WHERE {outcome.applied.description}"
    return DateGroupResult(
        grain=req.grain, rows=rows, total_groups=len(keys), groups_truncated=len(keys) > req.limit, missing_dates=missing,
        first_date=first.isoformat() if first else None, last_date=last.isoformat() if last else None,
        status="no_data" if not keys else ("warning" if warnings else "ok"),
        counts=counts_for(ds, outcome.matched, in_scope), warnings=warnings,
        trace=build_trace(ds, formula, req.model_dump(mode="json"), used, outcome.applied),
    )


def _period_value(ds, dcol, vcol, op, mask, start: date, grain: str, label: str) -> tuple[PeriodValue, list[bool]]:
    end = period_end(start, grain)
    sel = []
    vals = []
    first = last = None
    for i, keep in enumerate(mask):
        hit = False
        if keep and dcol.values[i] is not None:
            d = day_of(dcol.values[i])
            if start <= d <= end:
                hit = True
                first = d if first is None or d < first else first
                last = d if last is None or d > last else last
        sel.append(hit)
        if hit and vcol is not None:
            vals.append(vcol.values[i])
    n = sum(sel)
    a = compute(op, vals, n, vcol.type if vcol else None)
    pv = PeriodValue(label=label, start=start.isoformat(), end=end.isoformat(), value=to_text(a.value),
                     display=display_for(a.value, op), records=n,
                     first_date=first.isoformat() if first else None, last_date=last.isoformat() if last else None)
    return pv, sel


def compare_periods(ds: Dataset, req: PeriodComparisonRequest) -> tuple[PeriodComparisonResult, dict]:
    """Returns the result and raw Decimals (current, previous) for callers such as the KPI engine."""
    dcol = _date_column(ds, req.date_field)
    op, vcol = resolve_spec(ds, req.value)
    outcome = apply_filters(ds, req.filters)
    dated = [day_of(dcol.values[i]) for i, k in enumerate(outcome.mask) if k and dcol.values[i] is not None]
    if not dated:
        raise CalculationError(f"No records with a date in '{dcol.name}' match the filters, so no period can be compared.")
    data_min, data_max = min(dated), max(dated)
    if req.period:
        cur_start, source = parse_period(req.grain, req.period), "requested"
    else:
        cur_start, source = period_start(data_max, req.grain), "latest_in_data"
    prev_start = comparison_start(cur_start, req.grain, req.comparison)
    cur_label = period_key(cur_start, req.grain if req.grain != "month" else "month")[1]
    prev_label = period_key(prev_start, req.grain)[1]
    cur, cur_sel = _period_value(ds, dcol, vcol, op, outcome.mask, cur_start, req.grain, cur_label)
    prev, prev_sel = _period_value(ds, dcol, vcol, op, outcome.mask, prev_start, req.grain, prev_label)

    cur_v = as_decimal(compute(op, [vcol.values[i] for i, s in enumerate(cur_sel) if s] if vcol else [], cur.records,
                               vcol.type if vcol else None).value)
    prev_v = as_decimal(compute(op, [vcol.values[i] for i, s in enumerate(prev_sel) if s] if vcol else [], prev.records,
                                vcol.type if vcol else None).value)
    probe = compute(op, [], 0, vcol.type if vcol else None)
    if probe.value_type not in ("decimal", "integer"):
        raise UnsupportedFieldError("Period comparison needs a numeric result (sum, count, average, median, min or max of a number).")

    warnings = collect_warnings(ds, [c for c in (dcol, vcol) if c])
    message = None
    status = "ok"
    diff = pct = growth = None
    cur_end, prev_start_d = period_end(cur_start, req.grain), prev_start
    if cur.records == 0:
        warnings.append(WarningItem(code="no_current_data", message=f"No records fall in the current period {cur_label}."))
    elif data_max < cur_end:
        warnings.append(WarningItem(
            code="incomplete_current_period",
            message=f"Data ends on {data_max.isoformat()}, before the end of {cur_label} ({cur_end.isoformat()}); the current period may be incomplete."))
    if prev.records == 0:
        warnings.append(WarningItem(code="no_previous_data", message=f"No records fall in the comparison period {prev_label}; nothing to compare with."))
    elif data_min > prev_start_d:
        warnings.append(WarningItem(
            code="incomplete_previous_period",
            message=f"Data starts on {data_min.isoformat()}, after the start of {prev_label} ({prev_start_d.isoformat()}); the comparison period may be incomplete."))
    if cur.records == 0 or prev.records == 0 or cur_v is None or prev_v is None:
        status = "no_data"
        message = "A comparison needs data in both periods; the difference and change are not calculated."
    else:
        diff = CTX.subtract(cur_v, prev_v)
        if prev_v == ZERO:
            status = "undefined"
            message = "The previous period value is zero, so the percentage change is undefined."
        else:
            pct = CTX.multiply(CTX.divide(diff, abs(prev_v)), Decimal(100))
            growth = CTX.divide(diff, abs(prev_v))
            status = "warning" if warnings else "ok"
    integer = op in COUNT_OPS
    fmt = "number"
    in_scope = cur.records + prev.records
    with_value = sum(1 for i in range(ds.n_rows) if (cur_sel[i] or prev_sel[i]) and (vcol is None or vcol.values[i] is not None))
    formula = (f"{formula_text(op, vcol)} in {cur_label} vs {prev_label} "
               f"({'previous period' if req.comparison == 'previous_period' else 'year over year'}); "
               "change % = (current - previous) / |previous| x 100")
    if outcome.applied.description:
        formula += f" WHERE {outcome.applied.description}"
    result = PeriodComparisonResult(
        comparison=req.comparison, grain=req.grain, period_source=source,  # type: ignore[arg-type]
        current=cur, previous=prev,
        difference=dec_str(diff) if diff is not None else None,
        difference_display=format_display(diff, fmt, integer=integer) if diff is not None else None,
        percentage_change=dec_str(pct) if pct is not None else None,
        percentage_change_display=format_display(pct, "percentage") if pct is not None else None,
        growth_rate=dec_str(growth) if growth is not None else None,
        status=status, message=message,  # type: ignore[arg-type]
        counts=counts_for(ds, in_scope, with_value if vcol else None),
        warnings=warnings,
        trace=build_trace(ds, formula, req.model_dump(mode="json"), [c for c in (dcol, vcol) if c], outcome.applied),
    )
    return result, {"current": cur_v, "previous": prev_v, "difference": diff, "percentage_change": pct,
                    "growth_rate": growth, "round": round_result}
