"""Calendar periods. Periods are explicit [start, end] date ranges, never invented from missing data."""

import calendar
import re
from datetime import date, timedelta
from typing import Any

from app.modules.bi_engine.exceptions import CalculationError

MONTH_NAMES = list(calendar.month_name)[1:]


def day_of(v: Any) -> date:
    return v.date() if hasattr(v, "date") and callable(v.date) else v


def period_key(d: date, grain: str) -> tuple[tuple, str]:
    """(sortable key, label) of the period of `grain` containing d."""
    if grain == "year":
        return (d.year,), f"{d.year}"
    if grain == "quarter":
        q = (d.month - 1) // 3 + 1
        return (d.year, q), f"{d.year}-Q{q}"
    if grain in ("month", "year_month"):
        return (d.year, d.month), f"{d.year}-{d.month:02d}"
    if grain == "week":
        iy, iw, _ = d.isocalendar()
        return (iy, iw), f"{iy}-W{iw:02d}"
    if grain == "day":
        return (d.year, d.month, d.day), d.isoformat()
    if grain == "month_name":
        return (d.month,), MONTH_NAMES[d.month - 1]
    raise CalculationError(f"Unsupported date grain '{grain}'.")


def period_start(d: date, grain: str) -> date:
    if grain == "year":
        return date(d.year, 1, 1)
    if grain == "quarter":
        return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)
    if grain == "month":
        return date(d.year, d.month, 1)
    if grain == "week":
        return d - timedelta(days=d.weekday())  # ISO weeks start on Monday
    if grain == "day":
        return d
    raise CalculationError(f"Grain '{grain}' does not define a period.")


def shift(start: date, grain: str, n: int) -> date:
    if grain == "day":
        return start + timedelta(days=n)
    if grain == "week":
        return start + timedelta(weeks=n)
    months = {"month": 1, "quarter": 3, "year": 12}[grain] * n
    total = start.year * 12 + (start.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def period_end(start: date, grain: str) -> date:
    return shift(start, grain, 1) - timedelta(days=1)


def parse_period(grain: str, text: str) -> date:
    """Start date of the named period; raises CalculationError for malformed input."""
    t = text.strip()
    try:
        if grain == "year" and re.fullmatch(r"\d{4}", t):
            return date(int(t), 1, 1)
        if grain == "quarter" and (m := re.fullmatch(r"(\d{4})-Q([1-4])", t, re.IGNORECASE)):
            return date(int(m.group(1)), 3 * (int(m.group(2)) - 1) + 1, 1)
        if grain == "month" and (m := re.fullmatch(r"(\d{4})-(\d{2})", t)):
            return date(int(m.group(1)), int(m.group(2)), 1)
        if grain == "week" and (m := re.fullmatch(r"(\d{4})-W(\d{2})", t, re.IGNORECASE)):
            return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        if grain == "day" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            return date.fromisoformat(t)
    except ValueError:
        pass
    examples = {"year": "2024", "quarter": "2024-Q3", "month": "2024-09", "week": "2024-W37", "day": "2024-09-15"}
    raise CalculationError(f"'{text}' is not a valid {grain} period. Example: {examples[grain]}.")


def comparison_start(start: date, grain: str, comparison: str) -> date:
    if comparison == "previous_period":
        return shift(start, grain, -1)
    if comparison == "year_over_year":
        if grain in ("month", "quarter", "year"):
            return shift(start, "year" if grain == "year" else "month", -1 if grain == "year" else -12)
        raise CalculationError("Year-over-year comparison is available for month, quarter and year periods.")
    raise CalculationError(f"Unsupported comparison '{comparison}'.")
