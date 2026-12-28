"""Decimal arithmetic rules shared by every calculation.

* All arithmetic uses decimal.Decimal with a 28-digit context and ROUND_HALF_UP.
* Intermediate results are never rounded. Reported values are rounded half-up to 6 decimal places.
* Display strings round half-up to 2 decimals (counts: 0), with thousands separators.
* Floats read from a file are converted through repr() so 0.1 stays 0.1 (never 0.1000000000000000055...).
"""

from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from typing import Any

CTX = Context(prec=28, rounding=ROUND_HALF_UP)
RESULT_PLACES = Decimal("0.000001")
DISPLAY_PLACES = Decimal("0.01")
ZERO = Decimal(0)


def to_decimal(value: Any) -> Decimal:
    """Exact conversion; floats go through their shortest repr."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise TypeError("booleans are not numbers")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    return Decimal(str(value).strip())


def parse_decimal(value: Any) -> Decimal | None:
    """Parse user input; None if it is not a finite number."""
    try:
        if isinstance(value, bool) or value is None:
            return None
        d = to_decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return None
    return d if d.is_finite() else None


def round_result(value: Decimal) -> Decimal:
    return value.quantize(RESULT_PLACES, rounding=ROUND_HALF_UP, context=CTX)


def dec_str(value: Decimal) -> str:
    """Canonical string of a reported value (rounded, no exponent, no trailing zeros)."""
    text = format(round_result(value).normalize(), "f")
    return "0" if text in ("-0", "") else text


def format_display(value: Any, format_type: str = "number", *, integer: bool = False) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if not isinstance(value, Decimal):
        return str(value)
    places = Decimal(1) if integer else DISPLAY_PLACES
    q = value.quantize(places, rounding=ROUND_HALF_UP, context=CTX)
    text = f"{q:,f}"
    if text.startswith("-") and q == 0:
        text = text[1:]
    return f"{text}%" if format_type == "percentage" else text
