from datetime import date
from decimal import Decimal
from typing import Any

from app.modules.bi_engine.aggregations import compute, normalize, validate_field
from app.modules.bi_engine.aggregations.operations import LABELS, to_text
from app.modules.bi_engine.calculators.common import (
    build_trace,
    collect_warnings,
    counts_for,
)
from app.modules.bi_engine.calculators.dates import day_of, period_key
from app.modules.bi_engine.dataset import ColumnData, Dataset
from app.modules.bi_engine.exceptions import CalculationError, UnsupportedFieldError
from app.modules.bi_engine.filters import apply_filters
from app.modules.bi_engine.precision import dec_str, format_display
from app.modules.bi_engine.schemas.common import AggSpec, WarningItem
from app.modules.bi_engine.schemas.requests import AggregateRequest
from app.modules.bi_engine.schemas.results import AggregationResult, GroupRow
from app.modules.bi_engine.types import DATE_TYPES

COUNT_OPS = {"count", "count_distinct", "count_non_empty"}


def formula_text(op: str, col: ColumnData | None) -> str:
    return f"{LABELS[op]}({col.name})" if col else "COUNT(*)"


def display_for(value: Any, op: str, format_type: str = "number") -> str | None:
    if isinstance(value, Decimal) or op in COUNT_OPS:
        return format_display(Decimal(value) if isinstance(value, int) else value, format_type,
                              integer=op in COUNT_OPS)
    return format_display(value, format_type)


def resolve_spec(ds: Dataset, spec: AggSpec) -> tuple[str, ColumnData | None]:
    op = normalize(spec.aggregation)
    col = ds.field(spec.field) if spec.field else None
    validate_field(op, col.type if col else None, col.name if col else None)
    return op, col


def _label(v: Any) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, Decimal):
        return dec_str(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v)


def _sort_key(v: Any) -> tuple:
    if isinstance(v, str):
        return (v.casefold(), v)
    return (v,)


def _group(ds: Dataset, req: AggregateRequest, op: str, col: ColumnData | None, mask: list[bool]):
    gb = req.group_by
    assert gb is not None
    if gb.field.kind != "column":
        raise UnsupportedFieldError("Grouping is only supported by worksheet columns.")
    dim = ds.field(gb.field)
    if dim.type == "empty":
        raise UnsupportedFieldError(f"Field '{dim.name}' has no values and cannot be used for grouping.")
    if gb.date_grain and dim.type not in DATE_TYPES:
        raise UnsupportedFieldError(f"A date grain needs a date field, but '{dim.name}' has type '{dim.type}'.")
    groups: dict[Any, dict[str, Any]] = {}
    for i, keep in enumerate(mask):
        if not keep:
            continue
        v = dim.values[i]
        if v is None:
            gk, label, sk, empty = ("~empty",), None, (1,), True
        elif gb.date_grain:
            k, label = period_key(day_of(v), gb.date_grain)
            gk, sk, empty = k, (0, k), False
        else:
            label = _label(v)
            gk = (type(v).__name__, v) if dim.type != "mixed" else ("m", label)
            sk, empty = (0, _sort_key(v) if dim.type != "mixed" else (label,)), False
        g = groups.setdefault(gk, {"label": label, "sk": sk, "empty": empty, "vals": [], "n": 0})
        g["n"] += 1
        if col is not None:
            g["vals"].append(col.values[i])
    rows = []
    for g in groups.values():
        agg = compute(op, g["vals"], g["n"], col.type if col else None)
        rows.append((g, agg))
    rows.sort(key=lambda t: t[0]["sk"])
    if gb.sort_by == "value":
        has = [r for r in rows if r[1].value is not None]
        none = [r for r in rows if r[1].value is None]
        has.sort(key=lambda t: t[1].value, reverse=gb.sort_dir == "desc")
        rows = has + none
    elif gb.sort_dir == "desc":
        non_empty = [r for r in rows if not r[0]["empty"]][::-1]
        rows = non_empty + [r for r in rows if r[0]["empty"]]
    total = len(rows)
    out = [
        GroupRow(key=g["label"], is_empty=g["empty"], value=to_text(a.value), display=display_for(a.value, op),
                 records=g["n"], records_with_value=a.with_value, records_excluded=g["n"] - a.with_value)
        for g, a in rows[: gb.limit]
    ]
    return dim, out, total


def run_aggregation(ds: Dataset, req: AggregateRequest) -> AggregationResult:
    op = normalize(req.aggregation)
    col = ds.field(req.field) if req.field else None
    validate_field(op, col.type if col else None, col.name if col else None)
    outcome = apply_filters(ds, req.filters)
    mask = outcome.mask
    values = [col.values[i] for i, k in enumerate(mask) if k] if col else []
    agg = compute(op, values, outcome.matched, col.type if col else None)
    used = [c for c in (col,) if c]
    groups = total = None
    truncated = False
    formula = formula_text(op, col)
    if req.group_by:
        dim, groups, total = _group(ds, req, op, col, mask)
        used.append(dim)
        truncated = total > len(groups)
        formula += f" GROUP BY {dim.name}" + (f" ({req.group_by.date_grain})" if req.group_by.date_grain else "")
    if outcome.applied.description:
        formula += f" WHERE {outcome.applied.description}"
    warnings = collect_warnings(ds, used)
    if truncated:
        warnings.append(WarningItem(code="groups_truncated",
                                    message=f"Only the first {len(groups or [])} of {total} groups are shown."))
    no_data = agg.value is None and op not in COUNT_OPS
    status = "no_data" if no_data else ("warning" if warnings else "ok")
    if no_data and not outcome.matched:
        warnings.append(WarningItem(code="no_records", message="No records match the filters."))
    elif no_data:
        warnings.append(WarningItem(code="no_values", message="No non-empty values to aggregate; the result is empty, not zero."))
    return AggregationResult(
        operation=op, field=col.info() if col else None, value=to_text(agg.value),
        display=display_for(agg.value, op), value_type=agg.value_type, status=status,  # type: ignore[arg-type]
        counts=counts_for(ds, outcome.matched, agg.with_value if col else None),
        groups=groups, total_groups=total, groups_truncated=truncated, warnings=warnings,
        trace=build_trace(ds, formula, req.model_dump(mode="json"), used, outcome.applied),
    )


__all__ = ["CalculationError", "date", "resolve_spec", "run_aggregation"]
