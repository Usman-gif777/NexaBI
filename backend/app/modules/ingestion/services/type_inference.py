"""Value-based type inference. Column names are never used.

Kinds per cell: boolean, integer, decimal, currency, percentage, date, datetime, time, text, error.
Excel text cells are never parsed (a text cell "123" stays text). CSV cells are all text, so they
are parsed with conservative patterns; leading-zero strings (ZIP codes, IDs) stay text.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

INFERRED_TYPES = (
    "text", "integer", "decimal", "currency", "percentage", "boolean",
    "date", "datetime", "time", "mixed", "empty",
)
PHYSICAL = {
    "text": "text", "integer": "numeric", "decimal": "numeric", "currency": "numeric",
    "percentage": "numeric", "boolean": "boolean", "date": "date", "datetime": "datetime",
    "time": "time", "mixed": "mixed", "empty": "empty",
}
ERROR_VALUES = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!", "#ERROR!", "#GETTING_DATA"}

_INT = re.compile(r"^[+-]?(0|[1-9]\d*)$")
_INT_THOUSANDS = re.compile(r"^[+-]?\d{1,3}(,\d{3})+$")
_DEC = re.compile(r"^[+-]?(\d+\.\d+|\.\d+)$")
_DEC_THOUSANDS = re.compile(r"^[+-]?\d{1,3}(,\d{3})+\.\d+$")
_CUR = re.compile(r"^\(?([+-]?)\s*[$€£¥]\s*([+-]?)([\d,]+(\.\d+)?)\)?$")
_PCT = re.compile(r"^([+-]?\d+(\.\d+)?)\s?%$")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_ISO_DT = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(:(\d{2}))?(\.\d+)?$")
_SLASH = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")
_TIME = re.compile(r"^(\d{1,2}):(\d{2})(:(\d{2}))?$")


@dataclass
class ColumnType:
    inferred_type: str
    physical_type: str
    semantic_type: str | None
    confidence: float | None
    breakdown: dict[str, int] = field(default_factory=dict)
    dominant_type: str | None = None
    date_order: str | None = None  # 'day-first' | 'month-first' | 'ambiguous'
    coerced: list[Any] = field(default_factory=list)  # parsed value per non-empty cell (None for errors)


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def classify(value: Any, parse_text: bool) -> tuple[str, Any]:
    """Return (kind, normalised value). Slash dates return kind 'slash' with a tuple."""
    if isinstance(value, bool):
        return "boolean", value
    if isinstance(value, int):
        return "integer", float(value)
    if isinstance(value, float):
        return ("integer" if value.is_integer() else "decimal"), value
    if isinstance(value, datetime):
        return ("date" if value.time() == time(0, 0) else "datetime"), value
    if isinstance(value, date):
        return "date", datetime(value.year, value.month, value.day)
    if isinstance(value, time):
        return "time", value
    s = str(value)
    if s.strip().upper() in ERROR_VALUES:
        return "error", None
    if not parse_text:
        return "text", s
    t = s.strip()
    if t != s or not t:
        return "text", s  # whitespace-padded cells are kept as text, never silently trimmed
    low = t.lower()
    if low in ("true", "false"):
        return "boolean", low == "true"
    if _INT.match(t):
        return "integer", float(t)
    if _INT_THOUSANDS.match(t):
        return "integer", float(t.replace(",", ""))
    if _DEC.match(t):
        return "decimal", float(t)
    if _DEC_THOUSANDS.match(t):
        return "decimal", float(t.replace(",", ""))
    m = _CUR.match(t)
    if m:
        neg = (m.group(1) == "-" or m.group(2) == "-" or (t.startswith("(") and t.endswith(")")))
        try:
            num = float(m.group(3).replace(",", ""))
        except ValueError:
            return "text", s
        return "currency", -num if neg else num
    m = _PCT.match(t)
    if m:
        return "percentage", float(m.group(1)) / 100
    m = _ISO_DATE.match(t)
    if m:
        d = _safe_date(*map(int, m.groups()))
        return ("date", datetime(d.year, d.month, d.day)) if d else ("text", s)
    m = _ISO_DT.match(t)
    if m:
        g = m.groups()
        d = _safe_date(int(g[0]), int(g[1]), int(g[2]))
        if d:
            try:
                return "datetime", datetime(d.year, d.month, d.day, int(g[3]), int(g[4]), int(g[6] or 0))
            except ValueError:
                return "text", s
        return "text", s
    m = _SLASH.match(t)
    if m:
        return "slash", (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _TIME.match(t)
    if m:
        try:
            return "time", time(int(m.group(1)), int(m.group(2)), int(m.group(4) or 0))
        except ValueError:
            return "text", s
    return "text", s


def _resolve_slash(items: list[tuple[int, int, int]]) -> tuple[str, list[date | None]]:
    first_gt12 = any(a > 12 for a, _, _ in items)
    second_gt12 = any(b > 12 for _, b, _ in items)
    if first_gt12 and second_gt12:
        return "invalid", [None] * len(items)
    if first_gt12:
        order = "day-first"
    elif second_gt12:
        order = "month-first"
    else:
        order = "ambiguous"
    out = []
    for a, b, y in items:
        d, m = (a, b) if order == "day-first" else (b, a)  # ambiguous also assumes month-first
        # ambiguous: month-first is *assumed* for storage; the column is flagged, not silently trusted
        out.append(_safe_date(y, m, d))
    return order, out


def infer_column(values: list[Any], parse_text: bool, hints: Counter | None = None) -> ColumnType:
    """values: non-empty cells only."""
    if not values:
        return ColumnType("empty", "empty", None, None)
    kinds: list[str] = []
    coerced: list[Any] = []
    slash_idx: list[int] = []
    for v in values:
        kind, norm = classify(v, parse_text)
        kinds.append(kind)
        coerced.append(norm)
        if kind == "slash":
            slash_idx.append(len(kinds) - 1)
    date_order = None
    if slash_idx:
        order, resolved = _resolve_slash([coerced[i] for i in slash_idx])
        if order == "invalid" or any(r is None for r in resolved):
            for i in slash_idx:
                kinds[i], coerced[i] = "text", values[i]
        else:
            date_order = order
            for i, d in zip(slash_idx, resolved):
                kinds[i], coerced[i] = "date", datetime(d.year, d.month, d.day)
    counts = Counter(k for k in kinds if k != "error")
    n_errors = kinds.count("error")
    coerced = [None if k == "error" else c for k, c in zip(kinds, coerced)]
    total = sum(counts.values())
    if total == 0:
        return ColumnType("text", "text", None, None, {"error": n_errors}, "error", coerced=coerced)
    breakdown = dict(counts)
    if n_errors:
        breakdown["error"] = n_errors
    kset = set(counts)
    inferred: str
    if kset <= {"integer", "decimal"}:
        inferred = "decimal" if "decimal" in kset else "integer"
    elif kset <= {"integer", "decimal", "currency"} and "currency" in kset:
        inferred = "currency"
    elif kset <= {"percentage"} or kset <= {"percentage", "integer", "decimal"} and counts["percentage"] >= total * 0.8:
        inferred = "percentage" if "percentage" in kset else "decimal"
    elif kset <= {"date", "datetime"}:
        inferred = "datetime" if "datetime" in kset else "date"
    elif len(kset) == 1:
        inferred = next(iter(kset))
    else:
        inferred = "mixed"
    semantic = None
    if inferred in ("integer", "decimal") and hints:
        numeric_total = counts.get("integer", 0) + counts.get("decimal", 0)
        for hint in ("currency", "percentage"):
            if numeric_total and hints.get(hint, 0) / numeric_total >= 0.8:
                inferred = hint
                break
    if inferred in ("currency", "percentage"):
        semantic = inferred
    dominant, dom_count = counts.most_common(1)[0]
    confidence = round(dom_count / total, 4) if inferred == "mixed" else 1.0
    if date_order == "ambiguous":
        confidence = 0.6
    if inferred == "mixed":
        return ColumnType("mixed", "mixed", None, confidence, breakdown, dominant, date_order, coerced)
    return ColumnType(inferred, PHYSICAL[inferred], semantic, confidence, breakdown, dominant, date_order, coerced)
