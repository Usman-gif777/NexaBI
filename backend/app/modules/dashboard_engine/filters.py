"""Filter selections -> Phase 3 filter conditions, validation and display formatting.

Nothing here filters rows: it only builds `FilterCondition`/`FilterGroup` objects that the Phase 3
filter engine evaluates. Number formatting changes display strings only, never stored values.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from app.core.exceptions import AppError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.dataset import Dataset
from app.modules.bi_engine.schemas.common import FilterCondition, FilterGroup
from app.modules.bi_engine.types import kind_of
from app.modules.dashboard_engine.schemas.config import NumberFormat
from app.modules.dashboard_engine.schemas.selection import (
    FilterSelection,
    FilterType,
    FilterValue,
)

TRUE_WORDS = {"true", "yes", "1"}
GROUP_MAX = 20


class IncompatibleFilterError(AppError):
    status_code = 422
    code = "incompatible_filter"


FILTER_TYPE_KIND = {
    "select": "values", "multi_select": "values", "text": "text",
    "date_range": "date_range", "numeric_range": "numeric_range",
}


def allowed_kinds(column_type: str) -> set[str]:
    family = kind_of(column_type)
    if family == "text":
        return {"values", "text"}
    if family == "boolean":
        return {"values"}
    if family == "numeric":
        return {"values", "numeric_range"}
    if family == "date":
        return {"date_range"}
    return set()


def filter_types_for(column_type: str) -> list[FilterType]:
    kinds = allowed_kinds(column_type)
    out: list[FilterType] = []
    if "values" in kinds:
        out += ["select", "multi_select"]
    if "text" in kinds:
        out.append("text")
    if "date_range" in kinds:
        out.append("date_range")
    if "numeric_range" in kinds:
        out.append("numeric_range")
    return out


def _decimal(raw: str | None, label: str) -> Decimal | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        d = Decimal(raw.strip())
    except InvalidOperation as exc:
        raise IncompatibleFilterError(f"'{raw}' is not a valid number for {label}.") from exc
    if not d.is_finite():
        raise IncompatibleFilterError(f"'{raw}' is not a valid number for {label}.")
    return d


def _day(raw: str | None, label: str) -> date | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise IncompatibleFilterError(f"'{raw}' is not a valid date (use YYYY-MM-DD) for {label}.") from exc


def validate_value(column_name: str, column_type: str, kind: str, value: FilterValue) -> None:
    """Raise IncompatibleFilterError unless `value` is usable for this kind on this column type."""
    if kind not in allowed_kinds(column_type):
        raise IncompatibleFilterError(
            f"'{column_name}' is a {column_type} field and cannot be filtered with a {kind.replace('_', ' ')} filter."
        )
    if kind == "numeric_range":
        lo, hi = _decimal(value.min, column_name), _decimal(value.max, column_name)
        if lo is not None and hi is not None and lo > hi:
            raise IncompatibleFilterError(f"The minimum for '{column_name}' is greater than the maximum.")
    if kind == "date_range":
        a, b = _day(value.start, column_name), _day(value.end, column_name)
        if a is not None and b is not None and a > b:
            raise IncompatibleFilterError(f"The start date for '{column_name}' is after the end date.")


def validate_selection(ws: Worksheet, sel: FilterSelection) -> None:
    col = next((c for c in ws.columns if str(c.id) == sel.field.id), None) if sel.field.kind == "column" else None
    if col is None:
        raise IncompatibleFilterError("The filter field is not a column of that worksheet.")
    validate_value(col.display_name, col.inferred_type, sel.kind, sel.value)


def is_active(sel: FilterSelection) -> bool:
    v = sel.value
    if sel.kind == "values":
        return bool(v.values)
    if sel.kind == "text":
        return bool(v.text and v.text.strip())
    if sel.kind == "date_range":
        return bool(v.start or v.end)
    return bool(v.min not in (None, "") or v.max not in (None, ""))


def _chunk(conds: list[FilterCondition | FilterGroup], logic: str) -> FilterCondition | FilterGroup:
    if len(conds) == 1:
        return conds[0]
    while len(conds) > GROUP_MAX:
        conds = [
            FilterGroup(logic=logic, conditions=conds[i : i + GROUP_MAX])  # type: ignore[arg-type]
            for i in range(0, len(conds), GROUP_MAX)
        ]
    return FilterGroup(logic=logic, conditions=conds)  # type: ignore[arg-type]


def selection_condition(ds: Dataset, sel: FilterSelection) -> FilterCondition | FilterGroup | None:
    """The Phase 3 condition for an active selection (None when the selection is empty)."""
    if not is_active(sel):
        return None
    col = ds.field(sel.field)
    ctype = col.type
    validate_value(col.name, ctype, sel.kind, sel.value)
    v, f = sel.value, sel.field
    if sel.kind == "values":
        conds: list[FilterCondition | FilterGroup] = []
        for item in v.values or []:
            if item is None:
                conds.append(FilterCondition(field=f, operator="is_empty"))
            elif ctype == "boolean":
                conds.append(FilterCondition(
                    field=f, operator="is_true" if item.strip().lower() in TRUE_WORDS else "is_false"
                ))
            else:
                conds.append(FilterCondition(field=f, operator="equals", value=item, case_sensitive=True))
        return _chunk(conds, "or")
    if sel.kind == "text":
        assert v.text is not None
        return FilterCondition(field=f, operator="contains", value=v.text.strip())
    if sel.kind == "numeric_range":
        lo, hi = _decimal(v.min, col.name), _decimal(v.max, col.name)
        if lo is not None and hi is not None:
            return FilterCondition(field=f, operator="between", value=format(lo, "f"), value_to=format(hi, "f"))
        if lo is not None:
            return FilterCondition(field=f, operator="gte", value=format(lo, "f"))
        assert hi is not None
        return FilterCondition(field=f, operator="lte", value=format(hi, "f"))
    a, b = _day(v.start, col.name), _day(v.end, col.name)
    if a is not None and b is not None:
        return FilterCondition(field=f, operator="between", value=a.isoformat(), value_to=b.isoformat())
    if a is not None:
        return FilterGroup(logic="or", conditions=[
            FilterCondition(field=f, operator="equals", value=a.isoformat()),
            FilterCondition(field=f, operator="after", value=a.isoformat()),
        ])
    assert b is not None
    return FilterGroup(logic="or", conditions=[
        FilterCondition(field=f, operator="equals", value=b.isoformat()),
        FilterCondition(field=f, operator="before", value=b.isoformat()),
    ])


def describe_selection(ds: Dataset, sel: FilterSelection) -> str:
    name = ds.field(sel.field).name
    v = sel.value
    if sel.kind == "values":
        shown = ["(empty)" if x is None else x for x in (v.values or [])]
        head = ", ".join(shown[:3]) + (f" +{len(shown) - 3} more" if len(shown) > 3 else "")
        return f"{name} = {head}" if len(shown) == 1 else f"{name} in {head}"
    if sel.kind == "text":
        return f"{name} contains '{(v.text or '').strip()}'"
    lo, hi = (v.min, v.max) if sel.kind == "numeric_range" else (v.start, v.end)
    if lo and hi:
        return f"{name} between {lo} and {hi}"
    return f"{name} ≥ {lo}" if lo else f"{name} ≤ {hi}"


def merge_conditions(
    existing: FilterGroup | None, extras: list[FilterCondition | FilterGroup]
) -> FilterGroup | None:
    if not extras:
        return existing
    parts: list[FilterCondition | FilterGroup] = [*([existing] if existing else []), *extras]
    while len(parts) > GROUP_MAX:  # AND groups are limited to 20 members
        parts = [
            FilterGroup(logic="and", conditions=parts[i : i + GROUP_MAX])
            for i in range(0, len(parts), GROUP_MAX)
        ]
    return FilterGroup(logic="and", conditions=parts)


# ------------------------------------------------------------------ number formatting --------
CURRENCY_SYMBOLS = {
    "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "INR": "₹", "CNY": "¥", "CAD": "CA$", "AUD": "A$",
}


def apply_number_format(value: str | None, engine_display: str | None, nf: NumberFormat) -> str | None:
    """Format the engine's exact value string. 'auto' keeps the engine's own display untouched."""
    if value is None or nf.style == "auto":
        return engine_display
    try:
        d = Decimal(value)
    except InvalidOperation:
        return engine_display
    if not d.is_finite():
        return engine_display
    places = nf.decimals
    if places is None:
        shown = (engine_display or "").rstrip("%")
        places = len(shown.split(".")[1]) if "." in shown else 0
    with localcontext() as ctx:
        ctx.prec = 60
        q = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    negative = q < 0
    text = f"{abs(q):,f}" if nf.thousands else f"{abs(q):f}"
    if nf.style == "currency":
        sym = CURRENCY_SYMBOLS.get(nf.currency or "", f"{nf.currency} ")
        text = f"{sym}{text}"
    elif nf.style == "percent":
        text = f"{text}%"
    return f"-{text}" if negative else text


__all__ = [
    "IncompatibleFilterError", "allowed_kinds", "apply_number_format", "describe_selection", "filter_types_for",
    "is_active", "merge_conditions", "selection_condition", "validate_selection", "validate_value",
]
