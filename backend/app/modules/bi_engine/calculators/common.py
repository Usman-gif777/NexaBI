from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.modules.bi_engine.dataset import ColumnData, Dataset
from app.modules.bi_engine.schemas.common import (
    AppliedFilters,
    Counts,
    FieldInfo,
    Trace,
    WarningItem,
)
from app.modules.bi_engine.types import ENGINE_VERSION


def build_trace(ds: Dataset, formula: str, definition: dict[str, Any], used: list[ColumnData],
                applied: AppliedFilters) -> Trace:
    seen: dict[str, FieldInfo] = {}
    for c in used:
        seen.setdefault(f"{c.kind}:{c.id}", c.info())
    return Trace(
        engine_version=ENGINE_VERSION,
        calculated_at=datetime.now(UTC),
        worksheet_id=ds.worksheet_id,
        worksheet_name=ds.worksheet_name,
        data_source_filename=ds.data_source_filename,
        data_version=ds.data_version,
        formula=formula,
        definition=definition,
        source_fields=list(seen.values()),
        filters=applied,
    )


def collect_warnings(ds: Dataset, used: list[ColumnData], extra: list[WarningItem] | None = None) -> list[WarningItem]:
    out = list(ds.warnings)
    for c in used:
        if c.error_cells:
            out.append(WarningItem(code="error_cells",
                                   message=f"Field '{c.name}' has {c.error_cells} Excel error cell(s); they are treated as empty."))
        if c.type == "mixed":
            out.append(WarningItem(code="mixed_type_field",
                                   message=f"Field '{c.name}' mixes value types; treat its results with caution."))
        if c.kind == "measure":
            ev = ds._evaluated.get(c.id)
            if ev and ev.division_by_zero_count:
                out.append(WarningItem(code="division_by_zero",
                                       message=f"Measure '{c.name}' divided by zero in {ev.division_by_zero_count} row(s); those rows are empty, not zero."))
    out.extend(extra or [])
    seen: set[tuple[str, str]] = set()
    unique = []
    for w in out:
        if (w.code, w.message) not in seen:
            seen.add((w.code, w.message))
            unique.append(w)
    return unique


def counts_for(ds: Dataset, in_scope: int, with_value: int | None) -> Counts:
    wv = in_scope if with_value is None else with_value
    return Counts(total_records=ds.n_rows, records_in_scope=in_scope, filtered_out=ds.n_rows - in_scope,
                  records_with_value=wv, records_excluded=in_scope - wv)


def as_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    return None
