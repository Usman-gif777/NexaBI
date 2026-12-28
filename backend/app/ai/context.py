"""What the AI layer may be told about a workbook. This is a foundation, not a feature: nothing calls it yet.

Allowed: worksheet and column names/ids, data types, roles, profile counts, aggregation availability.
Never: cell values, sample values, rows, file names, notes, paths. Built only from the Phase 3 field
catalog (the existing data service), so the AI layer never opens a file itself.

Column *names* are sent as written and are not anonymised. Names that look personal are flagged and have
their profile counts withheld, but that is a heuristic that can miss things, not a privacy guarantee."""

import re

from pydantic import BaseModel, ConfigDict

from app.modules.bi_engine.schemas.entities import FieldCatalog

_SENSITIVE = re.compile(
    r"customer|client|patient|employee|e-?mail|phone|mobile|address|ssn|passport|iban|account|card|"
    r"password|birth|salary",
    re.IGNORECASE,
)


class AIColumnContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    data_type: str
    physical_type: str
    role: str
    usable: bool
    aggregations: list[str]
    possibly_sensitive: bool
    missing_count: int | None  # withheld for possibly sensitive columns
    distinct_count: int | None


class AIWorksheetContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    worksheet_id: str
    worksheet_name: str
    total_rows: int
    is_truncated: bool
    columns: list[AIColumnContext]


def looks_sensitive(name: str) -> bool:
    return bool(_SENSITIVE.search(name))


def build_worksheet_context(catalog: FieldCatalog) -> AIWorksheetContext:
    columns = []
    for f in catalog.fields:
        flagged = looks_sensitive(f.name)
        columns.append(
            AIColumnContext(
                id=f.id, name=f.name, data_type=f.data_type, physical_type=f.physical_type,
                role=f.role, usable=f.usable, aggregations=list(f.aggregations),
                possibly_sensitive=flagged,
                missing_count=None if flagged else f.missing_count,
                distinct_count=None if flagged else f.distinct_count,
            )
        )
    return AIWorksheetContext(
        worksheet_id=catalog.worksheet_id, worksheet_name=catalog.worksheet_name,
        total_rows=catalog.total_rows, is_truncated=catalog.is_truncated, columns=columns,
    )
