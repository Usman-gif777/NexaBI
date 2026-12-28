"""Structured filter engine. Filters are data (never code); they produce a row mask only.

Null rule: an empty cell never satisfies any comparison (including "does not equal" and
"does not contain"); only `is_empty` selects empty cells. Text matching is case-insensitive unless
`case_sensitive` is set. Date comparisons use the calendar date of the cell (time ignored); the
between operator is inclusive on both ends. Percentage columns are compared in percentage points.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.modules.bi_engine.dataset import ColumnData, Dataset
from app.modules.bi_engine.exceptions import InvalidFilterError
from app.modules.bi_engine.precision import parse_decimal
from app.modules.bi_engine.schemas.common import (
    AppliedFilters,
    FilterCondition,
    FilterGroup,
)
from app.modules.bi_engine.types import kind_of

OPERATORS: dict[str, list[str]] = {
    "text": ["equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with", "is_empty", "is_not_empty"],
    "numeric": ["equals", "not_equals", "gt", "gte", "lt", "lte", "between", "is_empty", "is_not_empty"],
    "date": ["equals", "before", "after", "between", "is_empty", "is_not_empty"],
    "boolean": ["is_true", "is_false", "is_empty", "is_not_empty"],
}
LABELS = {
    "equals": "equals", "not_equals": "does not equal", "contains": "contains", "not_contains": "does not contain",
    "starts_with": "starts with", "ends_with": "ends with", "is_empty": "is empty", "is_not_empty": "is not empty",
    "gt": "is greater than", "gte": "is greater than or equal to", "lt": "is less than",
    "lte": "is less than or equal to", "between": "is between", "before": "is before", "after": "is after",
    "is_true": "is true", "is_false": "is false",
}
MAX_DEPTH = 3
MAX_CONDITIONS = 30
NO_VALUE = {"is_empty", "is_not_empty", "is_true", "is_false"}


@dataclass
class FilterOutcome:
    mask: list[bool]
    applied: AppliedFilters
    matched: int


def _parse_date(value: Any, field: str) -> date:
    if isinstance(value, str):
        text = value.strip()
        try:
            return datetime.fromisoformat(text).date() if len(text) > 10 else date.fromisoformat(text)
        except ValueError:
            pass
    raise InvalidFilterError(f"'{value}' is not a valid date for field '{field}'. Use YYYY-MM-DD.")


def _compile_condition(ds: Dataset, cond: FilterCondition) -> tuple[list[bool], str]:
    col: ColumnData = ds.field(cond.field)
    kind = kind_of(col.type)
    if kind is None:
        raise InvalidFilterError(
            f"Field '{col.name}' has type '{col.type}', which cannot be filtered. "
            "Filterable types: text, numbers, dates and booleans."
        )
    op = cond.operator
    if op not in OPERATORS[kind]:
        raise InvalidFilterError(
            f"Operator '{op}' is not valid for {kind} field '{col.name}'. Valid operators: {', '.join(OPERATORS[kind])}."
        )
    vals = col.values
    label = f"{col.name} {LABELS[op]}"
    if op == "is_empty":
        return [v is None for v in vals], label
    if op == "is_not_empty":
        return [v is not None for v in vals], label
    if op in ("is_true", "is_false"):
        want = op == "is_true"
        return [v is not None and v is want for v in vals], label
    raw, raw_to = cond.value, cond.value_to
    if raw is None or (isinstance(raw, str) and raw == "" and kind != "text"):
        raise InvalidFilterError(f"Operator '{op}' on '{col.name}' requires a value.")
    if kind == "text":
        if not isinstance(raw, str):
            raise InvalidFilterError(f"Operator '{op}' on text field '{col.name}' requires a text value.")
        if len(raw) > 500:
            raise InvalidFilterError("Filter text values are limited to 500 characters.")
        norm = (lambda s: s) if cond.case_sensitive else (lambda s: s.casefold())
        needle = norm(raw)
        fn = {
            "equals": lambda s: s == needle, "not_equals": lambda s: s != needle,
            "contains": lambda s: needle in s, "not_contains": lambda s: needle not in s,
            "starts_with": lambda s: s.startswith(needle), "ends_with": lambda s: s.endswith(needle),
        }[op]
        return [v is not None and fn(norm(str(v))) for v in vals], f"{label} '{raw}'"
    if kind == "numeric":
        num = parse_decimal(raw)
        if num is None:
            raise InvalidFilterError(f"'{raw}' is not a valid number for field '{col.name}'.")
        if op == "between":
            hi = parse_decimal(raw_to)
            if hi is None:
                raise InvalidFilterError(f"'between' on '{col.name}' requires a second number (value_to).")
            if num > hi:
                raise InvalidFilterError(f"'between' on '{col.name}': the lower bound exceeds the upper bound.")
            return [v is not None and num <= v <= hi for v in vals], f"{label} {num:f} and {hi:f}"
        cmp: dict[str, Any] = {
            "equals": lambda v: v == num, "not_equals": lambda v: v != num, "gt": lambda v: v > num,
            "gte": lambda v: v >= num, "lt": lambda v: v < num, "lte": lambda v: v <= num,
        }
        fn = cmp[op]
        return [v is not None and fn(v) for v in vals], f"{label} {num:f}"
    # date
    d1 = _parse_date(raw, col.name)

    def day(v: Any) -> date:
        return v.date() if isinstance(v, datetime) else v

    if op == "between":
        if raw_to is None:
            raise InvalidFilterError(f"'between' on '{col.name}' requires an end date (value_to).")
        d2 = _parse_date(raw_to, col.name)
        if d1 > d2:
            raise InvalidFilterError(f"'between' on '{col.name}': the start date is after the end date.")
        return [v is not None and d1 <= day(v) <= d2 for v in vals], f"{label} {d1} and {d2}"
    dfn = {"equals": lambda v: day(v) == d1, "before": lambda v: day(v) < d1, "after": lambda v: day(v) > d1}[op]
    return [v is not None and dfn(v) for v in vals], f"{label} {d1}"


def _compile(ds: Dataset, node: FilterCondition | FilterGroup, depth: int, counter: list[int]) -> tuple[list[bool], str]:
    if isinstance(node, FilterCondition):
        counter[0] += 1
        if counter[0] > MAX_CONDITIONS:
            raise InvalidFilterError(f"Too many filter conditions (maximum {MAX_CONDITIONS}).")
        return _compile_condition(ds, node)
    if depth > MAX_DEPTH:
        raise InvalidFilterError(f"Filter groups are nested too deeply (maximum {MAX_DEPTH}).")
    parts = [_compile(ds, c, depth + 1, counter) for c in node.conditions]
    n = ds.n_rows
    joiner = " AND " if node.logic == "and" else " OR "
    if node.logic == "and":
        mask = [all(p[0][i] for p in parts) for i in range(n)]
    else:
        mask = [any(p[0][i] for p in parts) for i in range(n)]
    text = joiner.join(p[1] for p in parts)
    return mask, f"({text})" if len(parts) > 1 else text


def apply_filters(ds: Dataset, group: FilterGroup | None) -> FilterOutcome:
    if group is None:
        return FilterOutcome([True] * ds.n_rows, AppliedFilters(), ds.n_rows)
    counter = [0]
    mask, description = _compile(ds, group, 1, counter)
    return FilterOutcome(
        mask,
        AppliedFilters(count=counter[0], description=description, structured=group.model_dump(mode="json")),
        sum(mask),
    )


def operators_for(column_type: str) -> list[str]:
    kind = kind_of(column_type)
    return OPERATORS[kind] if kind else []


__all__ = ["OPERATORS", "Decimal", "FilterOutcome", "apply_filters", "operators_for"]
