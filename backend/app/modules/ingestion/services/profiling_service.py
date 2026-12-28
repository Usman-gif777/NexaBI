"""Worksheet and column profiling. Observations only: nothing is cleaned, dropped or imputed.

Formulas (all computed on the scanned rows; exact unless the sheet was truncated):
  total_rows        = data rows from the row after the header to the last non-empty row (interior blank rows included)
  empty_rows        = data rows with no value in any table column
  non_empty_cells   = cells holding a value (non-None)
  missing_cells     = total_rows * total_columns - non_empty_cells
  completeness_pct  = non_empty_cells / (total_rows * total_columns) * 100   (None when there is nothing to measure)
  duplicate_rows    = rows identical (value and type) to an earlier row; fully empty rows are excluded
  column null_pct   = empty_count / total_rows * 100
  column unique_pct = distinct_count / non_empty_count * 100
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

import pandas as pd

from app.modules.ingestion.services.column_detection import ColumnDef
from app.modules.ingestion.services.type_inference import ColumnType, infer_column
from app.modules.ingestion.types import ScanMeta

NUMERIC = {"integer", "decimal", "currency", "percentage"}
DATE_MIN = datetime(1900, 1, 1)
DATE_MAX = datetime(2100, 12, 31)
PROFILE_VERSION = 1


def jsonable(v: Any) -> Any:
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, float):
        return None if v != v else v  # noqa: PLR0124 - NaN check
    if isinstance(v, (int, str, bool)) or v is None:
        return v
    return str(v)


def _key(v: Any) -> tuple:
    if isinstance(v, bool):
        return ("b", v)
    if isinstance(v, (int, float)):
        return ("n", float(v))
    return (type(v).__name__, v)


@dataclass
class ColumnResult:
    definition: ColumnDef
    type: ColumnType
    stats: dict[str, Any]


@dataclass
class ProfileResult:
    stats: dict[str, Any]
    columns: list[ColumnResult]
    quality: list[dict[str, Any]] = field(default_factory=list)


def _top_values(values: list[Any], n: int = 5) -> list[dict[str, Any]]:
    counter = Counter(_key(v) for v in values)
    firsts: dict[tuple, Any] = {}
    for v in values:
        firsts.setdefault(_key(v), v)
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0][1])))[:n]
    return [{"value": jsonable(firsts[k]), "count": c} for k, c in ranked]


def _profile_column(cd: ColumnDef, cells: list[Any], parse_text: bool, hints: Counter | None) -> ColumnResult:
    total = len(cells)
    values = [v for v in cells if v is not None]
    ctype = infer_column(values, parse_text, hints)
    distinct_keys = {_key(v) for v in values}
    stats: dict[str, Any] = {
        "non_empty_count": len(values),
        "empty_count": total - len(values),
        "null_pct": round((total - len(values)) / total * 100, 4) if total else None,
        "distinct_count": len(distinct_keys),
        "unique_pct": round(len(distinct_keys) / len(values) * 100, 4) if values else None,
        "duplicate_values": len(values) - len(distinct_keys),
        "sample_values": [jsonable(v) for v in list(dict.fromkeys(values))[:5]] if values else [],
        "additional": {},
    }
    add = stats["additional"]
    coerced = [c for c in ctype.coerced if c is not None]
    if ctype.inferred_type in NUMERIC:
        nums = pd.Series([float(c) for c in coerced], dtype="float64")
        if len(nums):
            stats.update(min=float(nums.min()), max=float(nums.max()), mean=float(nums.mean()),
                         median=float(nums.median()), sum=float(nums.sum()))
            add["zero_count"] = int((nums == 0).sum())
            add["negative_count"] = int((nums < 0).sum())
    elif ctype.inferred_type in ("date", "datetime"):
        dts = [c for c in coerced if isinstance(c, datetime)]
        if dts:
            stats["earliest"], stats["latest"] = min(dts), max(dts)
    elif ctype.inferred_type == "boolean":
        add["true_count"] = sum(1 for c in coerced if c is True)
        add["false_count"] = sum(1 for c in coerced if c is False)
    if ctype.inferred_type in ("text", "mixed", "boolean"):
        texts = [str(v) for v in values]
        lens = [len(t) for t in texts]
        if lens:
            add["min_length"], add["max_length"] = min(lens), max(lens)
        add["top_values"] = _top_values(values)
    if ctype.inferred_type == "mixed":
        add["type_breakdown"] = ctype.breakdown
        add["dominant_type"] = ctype.dominant_type
    if ctype.date_order:
        add["date_order"] = ctype.date_order
    return ColumnResult(cd, ctype, stats)


def profile_table(
    columns: list[ColumnDef],
    data_rows: list[list[Any]],
    *,
    parse_text: bool,
    meta: ScanMeta,
    truncated: bool,
    file_warnings: list[str],
    has_header: bool,
) -> ProfileResult:
    total_rows, ncols = len(data_rows), len(columns)
    idxs = [c.position - 1 for c in columns]
    matrix = [[(r[i] if i < len(r) else None) for i in idxs] for r in data_rows]
    results = [
        _profile_column(cd, [row[j] for row in matrix], parse_text, meta.format_hints.get(cd.position - 1))
        for j, cd in enumerate(columns)
    ]
    non_empty = sum(1 for row in matrix for v in row if v is not None)
    empty_rows = sum(1 for row in matrix if all(v is None for v in row))
    seen: set[tuple] = set()
    dup_rows = 0
    for row in matrix:
        if all(v is None for v in row):
            continue
        k = tuple(None if v is None else _key(v) for v in row)
        if k in seen:
            dup_rows += 1
        else:
            seen.add(k)
    cells = total_rows * ncols
    stats = {
        "total_rows": total_rows,
        "total_columns": ncols,
        "empty_rows": empty_rows,
        "empty_columns": sum(1 for r in results if r.stats["non_empty_count"] == 0),
        "non_empty_cells": non_empty,
        "missing_cells": cells - non_empty,
        "duplicate_rows": dup_rows,
        "completeness_pct": round(non_empty / cells * 100, 4) if cells else None,
    }
    q: list[dict[str, Any]] = []

    def add(code: str, severity: str, message: str, count: int | None = None, columns_: list[str] | None = None):
        q.append({"code": code, "severity": severity, "message": message, "count": count, "columns": columns_ or []})

    if total_rows == 0:
        add("no_data_rows", "warning", "The worksheet has no data rows below the header.")
    if stats["missing_cells"]:
        names = [r.definition.display_name for r in results if r.stats["empty_count"]]
        add("missing_values", "info", f"{stats['missing_cells']} empty cells across {len(names)} column(s).",
            stats["missing_cells"], names[:20])
    for r in results:
        if r.stats["non_empty_count"] == 0:
            add("empty_column", "warning", f"Column '{r.definition.display_name}' has no values.", total_rows, [r.definition.display_name])
    if dup_rows:
        add("duplicate_rows", "info", f"{dup_rows} row(s) are exact repeats of an earlier row.", dup_rows)
    if empty_rows:
        add("empty_rows", "info", f"{empty_rows} blank row(s) sit between data rows.", empty_rows)
    if has_header:
        blanks = [c.column_reference for c in columns if c.is_blank_header]
        if blanks:
            add("blank_headers", "warning", f"{len(blanks)} column(s) have no header text.", len(blanks), blanks)
        dups = sorted({c.original_name.strip() for c in columns if c.is_duplicate_header and c.original_name})
        if dups:
            add("duplicate_headers", "warning", "Duplicate header names were kept and given unique display names.", len(dups), dups)
    for r in results:
        name, t = r.definition.display_name, r.type
        if t.inferred_type == "mixed":
            parts = ", ".join(f"{k}: {v}" for k, v in sorted(t.breakdown.items()))
            add("mixed_types", "warning", f"Column '{name}' mixes value types ({parts}).", sum(t.breakdown.values()), [name])
            if t.dominant_type in NUMERIC | {"date", "datetime"}:
                bad = t.breakdown.get("text", 0)
                if bad:
                    add("invalid_numeric" if t.dominant_type in NUMERIC else "invalid_dates", "warning",
                        f"Column '{name}' is mostly {t.dominant_type} but {bad} cell(s) are text.", bad, [name])
        if t.date_order == "ambiguous":
            add("ambiguous_date_format", "warning",
                f"Column '{name}' has day/month values that cannot be told apart; month-first was assumed.", None, [name])
        if t.inferred_type in ("date", "datetime"):
            dts = [c for c in t.coerced if isinstance(c, datetime)]
            odd = sum(1 for d in dts if d < DATE_MIN or d > DATE_MAX)
            if odd:
                add("suspicious_dates", "warning", f"Column '{name}' has {odd} date(s) outside 1900-2100.", odd, [name])
        if t.inferred_type == "text":
            groups: dict[str, set[str]] = {}
            for c in [v for v in t.coerced if v is not None]:
                groups.setdefault(str(c).strip().casefold(), set()).add(str(c))
            variants = sum(1 for g in groups.values() if len(g) > 1)
            if variants:
                add("inconsistent_formatting", "info",
                    f"Column '{name}' has {variants} value(s) that differ only by case or spacing.", variants, [name])
        if (t.breakdown or {}).get("error"):
            pass
    if meta.uncached_formula_cells:
        add("uncached_formulas", "warning",
            f"{meta.uncached_formula_cells} formula cell(s) have no stored result (never calculated or saved by another tool); they are shown as empty.",
            meta.uncached_formula_cells)
    if meta.error_cells:
        add("error_cells", "warning", f"{meta.error_cells} cell(s) contain Excel error values (e.g. #DIV/0!).", meta.error_cells)
    if truncated:
        add("truncated", "warning", "The worksheet exceeds the processing row limit; statistics cover only the scanned rows.")
    for w in file_warnings:
        add("file_warning", "info", w)
    stats["formula_cells"] = meta.formula_cells
    stats["uncached_formula_cells"] = meta.uncached_formula_cells
    stats["error_cells"] = meta.error_cells
    return ProfileResult(stats, results, q)
