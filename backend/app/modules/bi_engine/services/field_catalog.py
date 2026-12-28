"""Field catalog: which columns can be dimensions or measures, from Phase 2 types and profiles."""

from app.models.worksheet import Worksheet, WorksheetColumn
from app.modules.bi_engine.aggregations.operations import OPERATIONS
from app.modules.bi_engine.filters import operators_for
from app.modules.bi_engine.schemas.entities import CatalogField
from app.modules.bi_engine.types import DATE_TYPES, NUMERIC_TYPES

IDENTIFIER_UNIQUE_PCT = 95.0
IDENTIFIER_MIN_ROWS = 20  # too few rows cannot show that a column is an identifier


def suggest(col: WorksheetColumn) -> tuple[str, list[str]]:
    """(suggested role, reasons). Based on inferred type and profile only, never on the column name."""
    t = col.inferred_type
    p = col.profile
    if t == "empty":
        return "unusable", ["The column has no values."]
    if t == "mixed":
        return "restricted", ["The column mixes value types; it needs cleaning before it can be a measure."]
    if t == "text":
        return "dimension", ["Text values group naturally."]
    if t == "boolean":
        return "dimension", ["True/false values group naturally."]
    if t in DATE_TYPES:
        return "dimension", ["Dates are used for grouping and period comparison."]
    if t == "time":
        return "dimension", ["Time-of-day values can only be grouped."]
    if t in ("decimal", "currency", "percentage"):
        return "measure", [f"{t.capitalize()} values are normally aggregated."]
    if t == "integer":
        if p and p.unique_pct is not None and p.unique_pct >= IDENTIFIER_UNIQUE_PCT and p.non_empty_count >= IDENTIFIER_MIN_ROWS:
            return "dimension", ["Nearly every value is unique, which looks like an identifier. Change the role if it is a quantity."]
        return "measure", ["Integer values can be summed. Change the role if this is a code or category."]
    return "restricted", ["Unrecognised type."]


def allowed_roles(t: str) -> list[str]:
    if t in NUMERIC_TYPES:
        return ["dimension", "measure"]
    if t in ("text", "boolean", "date", "datetime", "time", "mixed"):
        return ["dimension"]
    return []


def aggregations_for(t: str) -> list[str]:
    if t == "empty":
        return []
    ops = ["count_non_empty", "count_distinct"]
    if t in NUMERIC_TYPES:
        ops = ["sum", "avg", "median", "min", "max", *ops]
    elif t in DATE_TYPES or t == "time":
        ops = ["min", "max", *ops]
    if t == "mixed":
        ops = ["count_non_empty", "count_distinct"]
    return [o for o in OPERATIONS if o in ops]


def build_entry(ws: Worksheet, col: WorksheetColumn, override: str | None) -> CatalogField:
    suggested, reasons = suggest(col)
    allowed = allowed_roles(col.inferred_type)
    role = override if override in allowed else suggested
    p = col.profile
    notes: list[str] = []
    if col.inferred_type == "mixed":
        notes.append("Mixed types: restricted to counting and grouping.")
    if col.inferred_type == "percentage":
        notes.append("Percentage values are used in percentage points (stored 0.15 = 15).")
    elif (p and col.inferred_type in ("decimal", "integer", "currency") and p.min_value is not None
          and p.max_value is not None and 0 <= p.min_value and p.max_value <= 1):
        notes.append("All values are between 0 and 1; they may be fractions (0.15 = 15%). The engine does not assume this.")
    if col.is_blank_header:
        notes.append("This column has no header text.")
    if col.is_duplicate_header:
        notes.append("This header appears more than once in the worksheet.")
    return CatalogField(
        id=str(col.id), name=col.display_name, original_name=col.original_name, column_reference=col.column_reference,
        position=col.position, worksheet_id=str(ws.id), worksheet_name=ws.name, data_type=col.inferred_type,
        physical_type=col.physical_type, semantic_type=col.semantic_type, suggested_role=suggested,  # type: ignore[arg-type]
        suggestion_reasons=reasons, role=role, role_source="user" if override in allowed and override else "suggested",  # type: ignore[arg-type]
        allowed_roles=allowed, usable=col.inferred_type != "empty", notes=notes,
        missing_count=p.empty_count if p else 0, null_pct=p.null_pct if p else None,
        distinct_count=p.distinct_count if p else 0, unique_pct=p.unique_pct if p else None,
        value_unit="percentage_points" if col.inferred_type == "percentage" else None,
        filter_operators=operators_for(col.inferred_type), aggregations=aggregations_for(col.inferred_type),
    )
