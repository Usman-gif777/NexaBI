"""Column identification: extent trimming, safe unique display names, Excel letters."""

from dataclasses import dataclass
from typing import Any


def column_letter(position: int) -> str:
    """1-based position -> Excel letters (1 -> A, 27 -> AA)."""
    letters = ""
    while position > 0:
        position, rem = divmod(position - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


@dataclass
class ColumnDef:
    position: int  # 1-based absolute sheet column
    column_reference: str
    original_name: str | None  # raw header text; None if blank / no header row
    display_name: str  # unique within the worksheet
    is_blank_header: bool
    is_duplicate_header: bool


def table_extent(header: list[Any] | None, data_rows: list[list[Any]]) -> tuple[int, int] | None:
    """(first, last) 0-based columns holding any content; interior empty columns are kept."""
    first, last = None, None
    for row in ([header] if header else []) + data_rows:
        for i, v in enumerate(row):
            if v is not None:
                first = i if first is None else min(first, i)
                last = i if last is None else max(last, i)
    return None if first is None else (first, last)


def build_columns(header: list[Any] | None, data_rows: list[list[Any]], max_columns: int) -> list[ColumnDef]:
    extent = table_extent(header, data_rows)
    if extent is None:
        return []
    first, last = extent
    last = min(last, first + max_columns - 1)
    used: set[str] = set()
    seen_originals: dict[str, int] = {}
    cols: list[ColumnDef] = []
    for idx in range(first, last + 1):
        pos = idx + 1
        raw = header[idx] if header and idx < len(header) else None
        original = None if raw is None else str(raw)
        text = original.strip() if original is not None else ""
        blank = header is not None and not text
        letter = column_letter(pos)
        if header is None:
            base = f"Column {letter}"
        elif blank:
            base = f"Unnamed ({letter})"
        else:
            base = text
        key = text.casefold() if text else None
        dup = key is not None and key in seen_originals
        if key is not None:
            seen_originals[key] = seen_originals.get(key, 0) + 1
        name, n = base, 1
        while name.casefold() in used:
            n += 1
            name = f"{base} ({n})"
        used.add(name.casefold())
        cols.append(ColumnDef(pos, letter, original, name, blank, dup))
    # mark the first occurrence of a duplicated name as duplicate too
    counts = {k: v for k, v in seen_originals.items() if v > 1}
    for c in cols:
        if c.original_name and c.original_name.strip().casefold() in counts:
            c.is_duplicate_header = True
    return cols
