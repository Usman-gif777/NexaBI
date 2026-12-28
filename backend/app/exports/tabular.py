"""Widget results as plain rows, shared by the CSV and XLSX exports, plus the spreadsheet-injection guard.

Only what the engine already calculated is written: aggregates and the rows of a table widget. Source records are never
exported, so nothing here may be described as "all data". A missing value stays empty; it is never written as 0.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from app.exports.content import kpi_lines
from app.exports.data import ExWidget

_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?$")
_PLAIN_DISPLAY = re.compile(r"^[+-]?[\$€£]?\d[\d,]*(\.\d+)?%?$")  # "-$5.00", "1,234.5", "12%": harmless to a spreadsheet
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$")
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")

KIND_LABEL = {"kpi": "KPI", "table": "Table", "scatter": "Scatter chart"}


def csv_safe(text: str | None) -> str:
    """Neutralise a value a spreadsheet could run as a formula (OWASP CSV injection). Plain numbers are left alone."""
    if text is None:
        return ""
    if text.startswith(_DANGEROUS) and not _PLAIN_DISPLAY.match(text):
        return "'" + text
    return text


def is_plain_number(text: str | None) -> bool:
    """A numeric string that would survive a round trip as a number (leading zeros mean it is an identifier)."""
    if text is None or not _NUMBER.match(text):
        return False
    digits = text.lstrip("+-")
    return not (len(digits) > 1 and digits.startswith("0") and not digits.startswith("0."))


def as_date(text: str | None) -> date | datetime | None:
    if text is None:
        return None
    try:
        if _ISO_DATE.match(text):
            return date.fromisoformat(text)
        if _ISO_DATETIME.match(text):
            return datetime.fromisoformat(text)
    except ValueError:
        return None
    return None


@dataclass
class Grid:
    """One rectangular block: header + rows. `raw` rows (unformatted engine values) exist only for charts and KPIs."""

    title: str
    header: list[str]
    rows: list[list[str | None]]
    raw: list[list[str | None]] | None = None
    numeric: list[bool] = field(default_factory=list)  # per column
    note: str | None = None


def widget_grid(w: ExWidget) -> Grid | None:
    """The tabular form of a widget, or None when it has nothing to export (error, empty, unavailable)."""
    r = w.result
    if r.kpi is not None:
        shown, _ = kpi_lines(w)
        k = r.kpi
        return Grid(w.title, ["Name", "Value"], [[k.name or w.title, None if k.value is None else shown]],
                    raw=[[k.name or w.title, k.value]], numeric=[False, True])
    if r.chart is not None:
        c = r.chart
        header = [c.dimension_name or "Category", *[s.name for s in c.series]]
        rows = [[cat, *[s.displays[i] for s in c.series]] for i, cat in enumerate(c.categories)]
        raw = [[cat, *[s.values[i] for s in c.series]] for i, cat in enumerate(c.categories)]
        note = f"Showing {c.shown_categories} of {c.total_categories} categories" if c.truncated else None
        return Grid(w.title, header, rows, raw=raw, numeric=[False] + [True] * len(c.series), note=note)
    if r.scatter is not None:
        s = r.scatter
        header = [s.dimension_name or "Label", s.x_name, s.y_name]
        rows = [[p.label, p.x_display, p.y_display] for p in s.points]
        raw = [[p.label, p.x, p.y] for p in s.points]
        note = f"Showing {s.shown_points} of {s.total_points} points" if s.truncated else None
        return Grid(w.title, header, rows, raw=raw, numeric=[False, True, True], note=note)
    if r.table is not None:
        t = r.table
        note = f"Showing {len(t.rows)} of {t.total_rows} rows" if (w.table_truncated or t.truncated) else None
        return Grid(w.title, [c.label for c in t.columns], [list(x) for x in t.rows], raw=None,
                    numeric=[c.numeric for c in t.columns], note=note)
    return None


def unique_headers(header: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for h in header:
        base = (h or "Column").strip() or "Column"
        n = seen.get(base.lower(), 0)
        seen[base.lower()] = n + 1
        out.append(base if n == 0 else f"{base} ({n + 1})")
    return out
