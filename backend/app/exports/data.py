"""Assembles what an export shows: the SAVED dashboard document plus the BI engine's own results for it.

The saved filters' preset values are applied exactly as the builder applies them (active ones only, through the same
selections the engine already understands). Tables are fetched page by page up to a limit; truncation is reported, never hidden.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.exports.errors import ExportInvalidError, ExportTooLargeError
from app.exports.schemas import MAX_WIDGETS_PER_EXPORT, ExportRequest
from app.modules.dashboard_engine.schemas.api import (
    DashboardRead,
    ResultsRequest,
    WidgetResult,
    WidgetResultsRequest,
)
from app.modules.dashboard_engine.schemas.config import (
    LayoutConfiguration,
    WidgetConfiguration,
)
from app.modules.dashboard_engine.schemas.selection import (
    FilterDefinitionRead,
    FilterSelection,
    FilterValue,
)
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.services.results_service import (
    DashboardResultsService,
)

MAX_TABLE_ROWS = 1000  # rows fetched per table widget; more is reported as truncated
TABLE_FETCH = 100  # the engine's maximum table page size
_KIND = {"select": "values", "multi_select": "values", "text": "text", "date_range": "date_range", "numeric_range": "numeric_range"}


@dataclass
class ExWidget:
    id: uuid.UUID
    title: str
    description: str
    visualization: str
    layout: LayoutConfiguration
    config: WidgetConfiguration
    result: WidgetResult
    table_truncated: bool = False  # more table rows exist than were exported


@dataclass
class ExPage:
    id: uuid.UUID
    name: str
    description: str
    widgets: list[ExWidget]


@dataclass
class ExDoc:
    dashboard_id: uuid.UUID
    name: str
    description: str
    project_name: str
    version: int
    status: str
    pages: list[ExPage]
    filters: list[tuple[str, str]]  # (filter title, human-readable value) of the filters applied
    scope_label: str
    exported_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    notes: list[str] = field(default_factory=list)

    @property
    def widgets(self) -> list[ExWidget]:
        return [w for p in self.pages for w in p.widgets]


def _active(kind: str, v: FilterValue) -> bool:
    if kind == "values":
        return bool(v.values)
    if kind == "text":
        return bool((v.text or "").strip())
    if kind == "date_range":
        return bool(v.start or v.end)
    return bool(v.min) or bool(v.max)


def _describe(kind: str, v: FilterValue) -> str:
    if kind == "values":
        return ", ".join("(empty)" if x is None else x for x in (v.values or []))
    if kind == "text":
        return f"contains “{(v.text or '').strip()}”"
    if kind == "date_range":
        return f"{v.start or '…'} to {v.end or '…'}"
    return f"{v.min or '…'} to {v.max or '…'}"


def selections_from_saved(defs: list[FilterDefinitionRead]) -> tuple[list[FilterSelection], list[tuple[str, str]]]:
    """Preset (default) values of the saved filters as engine selections; same rule as the builder's buildSelections."""
    sels: list[FilterSelection] = []
    shown: list[tuple[str, str]] = []
    for d in defs:
        kind = _KIND[d.filter_type]
        v = d.default_value or FilterValue()
        if d.worksheet_id is None or not _active(kind, v):
            continue
        if d.filter_type == "numeric_range" and v.min and v.max:
            try:
                if float(v.min) > float(v.max):
                    continue
            except ValueError:
                continue
        if d.filter_type == "date_range" and v.start and v.end and v.start > v.end:
            continue
        sels.append(FilterSelection(
            filter_id=d.id, origin="filter", scope=d.scope, page_id=d.page_id, widget_id=d.widget_id,
            worksheet_id=d.worksheet_id, field={"kind": "column", "id": d.column_id},  # type: ignore[arg-type]
            kind=kind, value=v,  # type: ignore[arg-type]
        ))
        shown.append((d.title, _describe(kind, v)))
    return sels, shown


class ExportDataBuilder:
    def __init__(self, dashboards: DashboardService, results: DashboardResultsService) -> None:
        self.dashboards = dashboards
        self.results = results

    def _select(self, dash: DashboardRead, req: ExportRequest) -> tuple[list, str]:
        pages = list(dash.pages)
        if req.scope == "dashboard":
            return [(p, None) for p in pages], "Entire dashboard"
        if req.scope == "pages":
            by_id = {p.id: p for p in pages}
            missing = [str(i) for i in req.page_ids if i not in by_id]
            if missing:
                raise ExportInvalidError("A selected page does not belong to this dashboard.")
            chosen = [by_id[i] for i in dict.fromkeys(req.page_ids)]
            names = ", ".join(p.name for p in chosen)
            return [(p, None) for p in chosen], f"Pages: {names}"
        for p in pages:
            for w in p.widgets:
                if w.id == req.widget_id:
                    return [(p, w.id)], f"Widget: {w.title}"
        raise ExportInvalidError("The selected widget does not belong to this dashboard.")

    def build(self, dashboard_id: uuid.UUID, req: ExportRequest) -> ExDoc:
        dash = self.dashboards.read(dashboard_id)
        if req.expected_version is not None and req.expected_version != dash.config_version:
            raise ExportInvalidError(
                "The dashboard was saved after you opened it. Reload it so the export uses the version you expect."
            )
        chosen, label = self._select(dash, req)
        if sum(len(p.widgets) if only is None else 1 for p, only in chosen) > MAX_WIDGETS_PER_EXPORT:
            raise ExportTooLargeError(f"An export can contain at most {MAX_WIDGETS_PER_EXPORT} widgets. Export fewer pages.")
        sels, shown = selections_from_saved(list(dash.filters))
        pages: list[ExPage] = []
        notes: list[str] = []
        for page, only in chosen:
            res = self.results.results(dashboard_id, ResultsRequest(page_id=page.id, selections=sels))
            by_id = {r.widget_id: r for r in res.widgets}
            widgets: list[ExWidget] = []
            for w in sorted(page.widgets, key=lambda x: (x.layout_configuration.y, x.layout_configuration.x)):
                if only is not None and w.id != only:
                    continue
                result = by_id[w.id]
                truncated = False
                if w.visualization_type == "table" and result.table is not None:
                    result, truncated = self._full_table(w.id, result, sels)
                widgets.append(ExWidget(
                    id=w.id, title=w.title, description=w.description, visualization=w.visualization_type,
                    layout=w.layout_configuration, config=w.configuration, result=result, table_truncated=truncated,
                ))
            pages.append(ExPage(page.id, page.name, page.description, widgets))
        if not any(p.widgets for p in pages):
            notes.append("This selection contains no widgets.")
        return ExDoc(
            dashboard_id=dash.id, name=dash.name, description=dash.description, project_name=dash.project_name,
            version=dash.config_version, status=dash.status, pages=pages, filters=shown, scope_label=label, notes=notes,
        )

    def _full_table(self, widget_id: uuid.UUID, first: WidgetResult, sels: list[FilterSelection]) -> tuple[WidgetResult, bool]:
        """Collect table rows page by page (up to MAX_TABLE_ROWS) so long tables can continue across pages."""
        total = first.table.total_rows
        want = min(total, MAX_TABLE_ROWS)
        rows: list[list[str | None]] = []
        base = first
        page = 1
        while len(rows) < want:
            r = self.results.widget_results(
                widget_id, WidgetResultsRequest(selections=sels, table_page=page, table_page_size=TABLE_FETCH,
                                               table_sort=first.table.sort, table_sort_dir=first.table.sort_dir),
            )
            if r.table is None or not r.table.rows:
                break
            base = r if page == 1 else base
            rows.extend(r.table.rows)
            page += 1
        if not rows:
            return first, total > 0
        merged = base.model_copy(deep=True)
        merged.title = first.title
        merged.table.rows = rows[:want]  # type: ignore[union-attr]
        merged.table.page = 1  # type: ignore[union-attr]
        merged.table.page_size = len(merged.table.rows)  # type: ignore[union-attr]
        return merged, total > want
