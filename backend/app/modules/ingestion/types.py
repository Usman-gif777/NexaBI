"""Plain data structures shared by readers and analysis services (no database, no I/O)."""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SheetInfo:
    name: str
    position: int  # 0-based order in the workbook
    is_hidden: bool
    merged_region_count: int | None = None  # None = reader cannot tell


@dataclass
class ScanMeta:
    """Facts gathered while reading cells, beyond their values."""

    formula_cells: int = 0
    uncached_formula_cells: int = 0  # formula present but no cached result stored in the file
    error_cells: int = 0  # cells holding Excel error values such as #DIV/0!
    # 0-based column index -> Counter of 'currency' / 'percentage' number-format categories
    format_hints: dict[int, Counter] = field(default_factory=dict)


@dataclass
class SheetScan:
    rows: list[list[Any]]  # trailing empty cells/rows trimmed; interior blanks preserved
    first_row_number: int  # 1-based sheet row number of rows[0]
    truncated: bool  # more non-empty rows exist beyond the row limit
    meta: ScanMeta
