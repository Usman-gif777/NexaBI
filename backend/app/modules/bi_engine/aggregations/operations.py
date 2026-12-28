"""The aggregation operations. COUNT DISTINCT and DISTINCT COUNT are one operation.

sum/avg/median: numeric only. min/max: numeric or date. count: rows in scope (field optional).
count_non_empty / count_distinct: any usable type. An aggregate of zero values is empty (None), not zero,
except counts, which are 0.
"""

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from app.modules.bi_engine.exceptions import CalculationError, UnsupportedFieldError
from app.modules.bi_engine.precision import CTX, ZERO, round_result
from app.modules.bi_engine.types import DATE_TYPES, NUMERIC_TYPES

ALIASES = {"distinct_count": "count_distinct", "average": "avg"}
OPERATIONS = ("sum", "count", "count_distinct", "avg", "min", "max", "median", "count_non_empty")
LABELS = {
    "sum": "SUM", "count": "COUNT", "count_distinct": "COUNT DISTINCT", "avg": "AVERAGE", "min": "MIN",
    "max": "MAX", "median": "MEDIAN", "count_non_empty": "COUNT NON-EMPTY",
}


def normalize(op: str) -> str:
    op = ALIASES.get(op, op)
    if op not in OPERATIONS:
        raise CalculationError(f"Unsupported aggregation '{op}'.")
    return op


def validate_field(op: str, field_type: str | None, field_name: str | None) -> None:
    if op == "count":
        return
    if field_type is None:
        raise CalculationError(f"{LABELS[op]} requires a field.")
    if field_type == "empty":
        raise UnsupportedFieldError(f"Field '{field_name}' has no values and cannot be aggregated.")
    if op in ("sum", "avg", "median") and field_type not in NUMERIC_TYPES:
        raise UnsupportedFieldError(
            f"{LABELS[op]} needs a numeric field, but '{field_name}' has type '{field_type}'."
        )
    if op in ("min", "max") and field_type not in NUMERIC_TYPES | DATE_TYPES | {"time"}:
        raise UnsupportedFieldError(
            f"{LABELS[op]} needs a numeric or date field, but '{field_name}' has type '{field_type}'."
        )


@dataclass
class AggValue:
    value: Any  # Decimal | date | datetime | time | int | None
    value_type: str
    with_value: int  # non-empty values that took part


def _key(v: Any) -> tuple:
    if isinstance(v, bool):
        return ("b", v)
    if isinstance(v, Decimal):
        return ("n", v)
    return (type(v).__name__, v)


def compute(op: str, values: list[Any], in_scope: int, field_type: str | None) -> AggValue:
    """values: the field's values for rows in scope (None = empty); in_scope = number of those rows."""
    present = [v for v in values if v is not None]
    n = len(present)
    if op == "count":
        return AggValue(in_scope, "integer", in_scope)
    if op == "count_non_empty":
        return AggValue(n, "integer", n)
    if op == "count_distinct":
        return AggValue(len({_key(v) for v in present}), "integer", n)
    vtype = "decimal" if field_type in NUMERIC_TYPES else (field_type or "text")
    if n == 0:
        return AggValue(None, vtype, 0)
    if op == "sum":
        total = ZERO
        for v in present:
            total = CTX.add(total, v)
        return AggValue(total, "decimal", n)
    if op == "avg":
        total = ZERO
        for v in present:
            total = CTX.add(total, v)
        return AggValue(round_result(CTX.divide(total, Decimal(n))), "decimal", n)
    if op == "median":
        s = sorted(present)
        mid = n // 2
        med = s[mid] if n % 2 else CTX.divide(CTX.add(s[mid - 1], s[mid]), Decimal(2))
        return AggValue(round_result(med), "decimal", n)
    if op in ("min", "max"):
        pick = min if op == "min" else max
        if field_type in DATE_TYPES:
            return AggValue(pick(present), field_type or "date", n)
        return AggValue(pick(present), vtype, n)
    raise CalculationError(f"Unsupported aggregation '{op}'.")  # pragma: no cover


def to_text(value: Any) -> str | None:
    """Canonical string of any aggregation value."""
    from app.modules.bi_engine.precision import dec_str

    if value is None:
        return None
    if isinstance(value, Decimal):
        return dec_str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return str(value)
