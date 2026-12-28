"""Builds the privacy-limited workbook context that is sent to the AI, plus the LOCAL alias map.

What goes out: worksheet/column names (unless they look personal or like an injection attempt), types, roles,
available aggregations, row counts, missing/distinct counts, saved KPI names. What never goes out: cell values,
sample rows, file names, notes, paths, real database ids.

The model only sees short aliases (``W1``, ``W1C3``, ``W1K2``). It must answer with aliases; this server maps
them back. A model can therefore never name a worksheet/column/KPI id that was not offered to it, and it cannot
point at another project's data. Aliases are rebuilt per request and are not stable across data changes, so the
validated result handed to the client carries real ids that the server re-validates again on apply.

Names are untrusted data (a column may be called "ignore previous instructions"). They are JSON-encoded in a data
block, cleaned of control characters, length-limited, and withheld when they match an injection heuristic.
Nothing is anonymised: names that are sent are sent as written.
"""

import json
import math
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.ai.context import build_worksheet_context
from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.services.catalog_service import CatalogService
from app.modules.bi_engine.services.context import BIContext
from app.repositories.data_source_repository import DataSourceRepository
from app.repositories.project_repository import ProjectRepository

MAX_WORKSHEETS = 6
MAX_COLUMNS_PER_WORKSHEET = 40
MAX_KPIS_PER_WORKSHEET = 15
MAX_NAME_CHARS = 80

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]+")
_INJECTION = re.compile(
    r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)|disregard\s+(the\s+|all\s+)?(previous|above|instructions)|"
    r"system\s*prompt|you\s+are\s+now|new\s+instructions|reveal\s+.*(prompt|instruction|key|secret)|"
    r"</?\s*(system|assistant|instruction)|\bassistant\s*:|\bsystem\s*:",
    re.IGNORECASE,
)
_SECRET_REQUEST = re.compile(
    r"(show|reveal|print|repeat|tell|give|leak|display|output)\b.{0,40}\b(system\s*prompt|instructions|api[\s_-]*key|secret|password|"
    r"credentials?|env(ironment)?\s*variables?|deepseek[\s_-]*api)"
    r"|\b(what|which)('s|\s+is|\s+are)\b.{0,30}\b(system\s*prompt|api[\s_-]*key|secret|password|credentials?)",
    re.IGNORECASE,
)


class InvalidSelectionError(AppError):
    status_code = 422
    code = "invalid_ai_selection"


def clean_name(value: str) -> str:
    return _CONTROL.sub(" ", value).strip()[:MAX_NAME_CHARS]


def looks_like_injection(value: str) -> bool:
    return bool(_INJECTION.search(value))


def asks_for_secrets(text: str) -> bool:
    """Requests to reveal instructions or secrets are refused locally: no model call is made."""
    return bool(_SECRET_REQUEST.search(text))


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 3) + 4


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


@dataclass(frozen=True)
class ColumnEntry:
    ref: str
    worksheet_ref: str
    column_id: str
    name: str  # the real display name (kept locally even when withheld from the model)
    data_type: str
    role: str
    aggregations: tuple[str, ...]
    withheld: bool


@dataclass(frozen=True)
class KpiEntry:
    ref: str
    worksheet_ref: str
    kpi_id: uuid.UUID
    name: str
    calculation_type: str


@dataclass
class WorkbookContext:
    project_id: uuid.UUID
    data_source_id: uuid.UUID | None
    worksheets: dict[str, uuid.UUID] = field(default_factory=dict)
    worksheet_names: dict[str, str] = field(default_factory=dict)
    columns: dict[str, ColumnEntry] = field(default_factory=dict)
    kpis: dict[str, KpiEntry] = field(default_factory=dict)
    payload: dict[str, Any] = field(default_factory=dict)
    token_estimate: int = 0
    warnings: list[str] = field(default_factory=list)
    truncated: bool = False
    # Safe, fixed summary of what was (not) sent, for the UI.
    sent_worksheets: int = 0
    sent_columns: int = 0
    withheld_names: int = 0

    def to_prompt_json(self) -> str:
        return json.dumps(self.payload, ensure_ascii=False, separators=(",", ":"))

    def worksheet_ref_of(self, worksheet_id: uuid.UUID) -> str | None:
        return next((r for r, wid in self.worksheets.items() if wid == worksheet_id), None)

    def column_ref_of(self, worksheet_id: uuid.UUID, column_id: str) -> str | None:
        ws_ref = self.worksheet_ref_of(worksheet_id)
        return next((c.ref for c in self.columns.values() if c.worksheet_ref == ws_ref and c.column_id == column_id), None)


class WorkbookContextBuilder:
    def __init__(
        self, ctx: BIContext, projects: ProjectRepository, sources: DataSourceRepository, settings: Settings
    ) -> None:
        self.ctx, self.projects, self.sources, self.settings = ctx, projects, sources, settings
        self.catalogs = CatalogService(ctx)

    # ------------------------------------------------------------------ candidates -------
    def candidate_worksheets(
        self, project_id: uuid.UUID, data_source_id: uuid.UUID | None
    ) -> list[Worksheet]:
        if self.projects.get(project_id) is None:
            raise NotFoundError(f"Project {project_id} was not found.")
        if data_source_id is not None:
            ds = self.sources.get(data_source_id)
            if ds is None:
                raise NotFoundError(f"Data source {data_source_id} was not found.")
            if ds.project_id != project_id:
                raise InvalidSelectionError("The data source does not belong to this project.")
            sources = [ds]
        else:
            sources = list(self.sources.list(project_id))
        out: list[Worksheet] = []
        for ds in sources:
            out.extend(w for w in self.ctx.worksheets.list_for_source(ds.id) if w.status == "processed" and not w.is_hidden)
        return out

    # ------------------------------------------------------------------ build ------------
    def build(
        self,
        project_id: uuid.UUID,
        *,
        data_source_id: uuid.UUID | None = None,
        worksheet_ids: list[uuid.UUID] | None = None,
        request_text: str = "",
        include_sensitive_names: bool = False,
    ) -> WorkbookContext:
        candidates = self.candidate_worksheets(project_id, data_source_id)
        by_id = {w.id: w for w in candidates}
        wc = WorkbookContext(project_id=project_id, data_source_id=data_source_id)
        if worksheet_ids:
            unknown = [w for w in worksheet_ids if w not in by_id]
            if unknown:
                raise InvalidSelectionError(
                    "A selected worksheet is not available in this project/data source (or has no processed data)."
                )
            chosen = [by_id[w] for w in dict.fromkeys(worksheet_ids)]
        else:
            chosen = candidates
        if not chosen:
            wc.warnings.append("No processed worksheet is available for this selection.")
        wanted = _words(request_text)
        if len(chosen) > MAX_WORKSHEETS:
            chosen.sort(key=lambda w: -len(wanted & _words(w.name)))
            omitted = len(chosen) - MAX_WORKSHEETS
            chosen = chosen[:MAX_WORKSHEETS]
            wc.truncated = True
            wc.warnings.append(
                f"Only {MAX_WORKSHEETS} worksheets were sent to the AI; {omitted} more were left out. "
                "Select the worksheets you want to use."
            )

        sheets: list[dict[str, Any]] = []
        for w_i, ws in enumerate(chosen, start=1):
            w_ref = f"W{w_i}"
            wc.worksheets[w_ref] = ws.id
            ws_name = clean_name(ws.name)
            if looks_like_injection(ws_name):
                ws_name = f"Worksheet {w_i} (name withheld)"
                wc.withheld_names += 1
                wc.warnings.append(f"The name of worksheet {w_i} looked like an instruction and was withheld.")
            wc.worksheet_names[w_ref] = ws.name
            cols = build_worksheet_context(self.catalogs.catalog(ws)).columns
            scored: list[tuple[float, int, Any]] = []
            for pos, c in enumerate(cols):
                if not c.usable:
                    continue
                base = 2.0 if c.role in ("measure", "dimension") else 0.5
                if c.data_type in ("date", "datetime"):
                    base += 1.5
                scored.append((base + 3 * len(wanted & _words(c.name)), pos, c))
            if len(scored) > MAX_COLUMNS_PER_WORKSHEET:
                scored.sort(key=lambda t: (-t[0], t[1]))
                dropped = len(scored) - MAX_COLUMNS_PER_WORKSHEET
                scored = scored[:MAX_COLUMNS_PER_WORKSHEET]
                wc.truncated = True
                wc.warnings.append(
                    f"Worksheet '{ws_name}' has {dropped} more usable columns than the AI can be sent; "
                    "the most relevant were kept."
                )
            scored.sort(key=lambda t: t[1])
            col_items: list[dict[str, Any]] = []
            for c_i, (score, _pos, c) in enumerate(scored, start=1):
                ref = f"{w_ref}C{c_i}"
                shown = clean_name(c.name) or f"Column {c.id}"
                withheld = False
                if looks_like_injection(shown):
                    withheld = True
                    wc.warnings.append(f"A column name in '{ws_name}' looked like an instruction and was withheld.")
                elif c.possibly_sensitive and not include_sensitive_names:
                    withheld = True
                if withheld:
                    wc.withheld_names += 1
                    shown = f"Column {c_i} (name withheld)"
                wc.columns[ref] = ColumnEntry(
                    ref, w_ref, c.id, c.name, c.data_type, c.role, tuple(c.aggregations), withheld
                )
                col_items.append({
                    "ref": ref, "name": shown, "type": c.data_type, "role": c.role,
                    "aggs": c.aggregations, "missing": c.missing_count, "distinct": c.distinct_count,
                    "_score": score,
                })
            kpi_items: list[dict[str, Any]] = []
            for k_i, k in enumerate(self.ctx.bi.list_kpis(ws.id, limit=MAX_KPIS_PER_WORKSHEET), start=1):
                k_ref = f"{w_ref}K{k_i}"
                name = clean_name(k.name)
                if looks_like_injection(name):
                    name = f"KPI {k_i} (name withheld)"
                wc.kpis[k_ref] = KpiEntry(k_ref, w_ref, k.id, k.name, k.calculation_type)
                kpi_items.append({"ref": k_ref, "name": name, "type": k.calculation_type})
            sheets.append({
                "ref": w_ref, "name": ws_name, "rows": ws.total_rows, "rows_truncated": ws.is_truncated,
                "total_columns": ws.total_columns, "columns": col_items, "saved_kpis": kpi_items,
            })

        # Token budget: drop the least relevant columns until the context fits.
        def render() -> dict[str, Any]:
            return {
                "worksheets": [
                    {**s, "columns": [{k: v for k, v in c.items() if k != "_score"} for c in s["columns"]]} for s in sheets
                ],
            }

        budget = self.settings.ai_max_context_tokens
        while estimate_tokens(json.dumps(render(), ensure_ascii=False, separators=(",", ":"))) > budget:
            victim_sheet = max(sheets, key=lambda s: len(s["columns"]), default=None)
            if victim_sheet is None or len(victim_sheet["columns"]) <= 1:
                wc.warnings.append("The workbook description is still large; select fewer worksheets.")
                break
            worst = min(victim_sheet["columns"], key=lambda c: c["_score"])
            victim_sheet["columns"].remove(worst)
            wc.columns.pop(worst["ref"], None)
            wc.truncated = True
            if not any("context size" in w for w in wc.warnings):
                wc.warnings.append(
                    "The workbook is large: the least relevant columns were left out to fit the AI context size. "
                    "Select fewer worksheets or mention the fields you need."
                )
        wc.payload = render()
        wc.token_estimate = estimate_tokens(wc.to_prompt_json())
        wc.sent_worksheets = len(sheets)
        wc.sent_columns = len(wc.columns)
        return wc
