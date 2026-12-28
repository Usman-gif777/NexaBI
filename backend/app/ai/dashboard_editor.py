"""Applies validated AI change requests to a copy of a dashboard document.

The model proposes closed actions on refs (P1 pages, D1 widgets, W1C2 columns); this module resolves every ref
against the document the server holds, re-validates each touched widget with the existing WidgetValidator, and
reports every change as applied or rejected with a reason. It never substitutes a column, aggregation or type, never
creates KPIs, and never saves anything: the result is a proposal the user accepts into the editor draft.
"""

import uuid
from typing import Any

from pydantic import ValidationError

from app.ai.dashboard_schemas import ProposedWidget
from app.ai.edit_schemas import EditChange
from app.ai.spec import AIChange
from app.ai.spec_resolver import SpecResolver, _Reject, _schema_message
from app.ai.workbook_context import WorkbookContext, clean_name, looks_like_injection
from app.core.exceptions import AppError
from app.modules.dashboard_engine.layouts.engine import next_position
from app.modules.dashboard_engine.schemas.builder import (
    DocFilter,
    DocPage,
    DocumentSave,
    DocWidget,
)
from app.modules.dashboard_engine.schemas.config import (
    AggregationSource,
    KPISource,
    WidgetBody,
)
from app.modules.dashboard_engine.validators.widget_validator import (
    InvalidWidgetError,
    WidgetValidator,
)

ACTIONS = {
    "add_widget", "remove_widget", "change_visualization", "rename_widget", "set_sorting", "set_limit",
    "add_filter", "add_page", "rename_page", "remove_page",
}
MAX_WIDGETS_PER_PAGE = 60
MAX_PAGES = 50


def widget_refs(doc: DocumentSave) -> dict[str, uuid.UUID]:
    out: dict[str, uuid.UUID] = {}
    n = 0
    for page in doc.pages:
        for w in page.widgets:
            n += 1
            out[f"D{n}"] = w.id
    return out


def page_refs(doc: DocumentSave) -> dict[str, uuid.UUID]:
    return {f"P{i + 1}": p.id for i, p in enumerate(doc.pages)}


def safe_text(text: str, limit: int = 80) -> str:
    """Titles and names come from the user's draft: untrusted text. Anything instruction-like is withheld."""
    t = clean_name(text)[:limit]
    return "(title withheld)" if looks_like_injection(t) else t


def summarise(doc: DocumentSave, wc: WorkbookContext, kpi_worksheet: Any) -> dict[str, Any]:
    """What the model may know about the current dashboard: structure and aliases, never values."""
    kpi_ref = {k.kpi_id: k.ref for k in wc.kpis.values()}
    pages: list[dict[str, Any]] = []
    n = 0
    for pi, page in enumerate(doc.pages):
        widgets = []
        for w in page.widgets:
            n += 1
            b = w.body
            src = b.source_definition
            d: dict[str, Any] = {"ref": f"D{n}", "type": b.visualization_type, "title": safe_text(b.title)}
            ws_id = b.source_worksheet_id
            if isinstance(src, KPISource):
                d["kpi"] = kpi_ref.get(src.kpi_id, "saved KPI")
                ws_id = ws_id or kpi_worksheet(src.kpi_id)
            elif isinstance(src, AggregationSource) and ws_id:
                if src.dimension:
                    d["dimension"] = wc.column_ref_of(ws_id, src.dimension.id) or "other column"
                d["measures"] = [
                    {"field": (wc.column_ref_of(ws_id, m.field.id) or "other column") if m.field else None,
                     "aggregation": m.aggregation} for m in src.measures
                ]
                d.update(sort_by=src.sort_by, sort_dir=src.sort_dir, limit=src.limit)
                if src.date_grain:
                    d["date_grain"] = src.date_grain
            if ws_id and (ref := wc.worksheet_ref_of(ws_id)):
                d["worksheet"] = ref
            widgets.append(d)
        pages.append({"ref": f"P{pi + 1}", "name": safe_text(page.name), "widgets": widgets})
    return {"title": safe_text(doc.name), "pages": pages, "filters": len(doc.filters)}


class DashboardEditor:
    def __init__(self, validator: WidgetValidator, resolver: SpecResolver, project_id: uuid.UUID) -> None:
        self.validator, self.resolver, self.project_id = validator, resolver, project_id

    # ------------------------------------------------------------------ helpers ----------
    def _rebuild(self, body: WidgetBody, **updates: Any) -> WidgetBody:
        """Re-run every schema rule on the changed body, then the engine's own widget validation."""
        data = body.model_dump(mode="json")
        for key, value in updates.items():
            if key == "source":
                data["source_definition"] = {**data["source_definition"], **value}
            else:
                data[key] = value
        try:
            new = WidgetBody.model_validate(data)
            return self.validator.validate(new, self.project_id).body
        except ValidationError as exc:
            raise _Reject("invalid_widget", _schema_message(exc)) from exc
        except (InvalidWidgetError, AppError) as exc:
            raise _Reject("invalid_widget", exc.message) from exc

    @staticmethod
    def _find(doc: DocumentSave, widget_id: uuid.UUID) -> tuple[DocPage, DocWidget]:
        for page in doc.pages:
            for w in page.widgets:
                if w.id == widget_id:
                    return page, w
        raise _Reject("widget_gone", "That widget was already removed by an earlier change.")

    # ------------------------------------------------------------------ apply ------------
    def apply(
        self, doc: DocumentSave, wc: WorkbookContext, raw_changes: list[dict[str, Any]]
    ) -> tuple[DocumentSave, list[EditChange], list[uuid.UUID]]:
        original_widgets, original_pages = widget_refs(doc), page_refs(doc)  # refs always mean the ORIGINAL document
        work = doc.model_copy(deep=True)
        report: list[EditChange] = []
        changed: list[uuid.UUID] = []
        for i, raw in enumerate(raw_changes):
            action = str(raw.get("action", ""))[:40] if isinstance(raw, dict) else ""
            try:
                if action not in ACTIONS:
                    raise _Reject("unsupported_action", f"'{action or 'unknown'}' is not an action NexaBI can apply.")
                try:
                    change = AIChange.model_validate(raw)
                except ValidationError as exc:
                    raise _Reject("invalid_change", _schema_message(exc)) from exc
                trial = work.model_copy(deep=True)
                description, title, touched, destructive = self._one(trial, wc, change, original_widgets, original_pages)
                work = trial
                changed += touched
                report.append(EditChange(index=i, action=action, description=description, status="applied",
                                         widget_title=title, destructive=destructive))
            except _Reject as rej:
                report.append(EditChange(index=i, action=action or "unknown", description=f"Change {i + 1}",
                                         status="rejected", code=rej.code, reason=rej.message))
        return work, report, list(dict.fromkeys(changed))

    def _widget(self, doc: DocumentSave, ref: str | None, refs: dict[str, uuid.UUID]) -> tuple[DocPage, DocWidget]:
        if not ref or ref not in refs:
            raise _Reject("unknown_widget", "That widget is not on this dashboard.")
        return self._find(doc, refs[ref])

    def _page(self, doc: DocumentSave, ref: str | None, refs: dict[str, uuid.UUID]) -> DocPage:
        if not ref or ref not in refs:
            raise _Reject("unknown_page", "That page is not on this dashboard.")
        for p in doc.pages:
            if p.id == refs[ref]:
                return p
        raise _Reject("page_gone", "That page was already removed by an earlier change.")

    def _one(
        self, doc: DocumentSave, wc: WorkbookContext, c: AIChange, wrefs: dict[str, uuid.UUID], prefs: dict[str, uuid.UUID]
    ) -> tuple[str, str | None, list[uuid.UUID], bool]:
        a = c.action
        if a == "add_widget":
            page = self._page(doc, c.page or "P1", prefs)
            if len(page.widgets) >= MAX_WIDGETS_PER_PAGE:
                raise _Reject("page_full", "That page already holds the maximum number of widgets.")
            if not c.new_widget:
                raise _Reject("invalid_change", "add_widget needs a widget description.")
            proposed: ProposedWidget = self.resolver.resolve_widget(wc, c.new_widget)
            if proposed.body is None:
                raise _Reject("new_kpi_not_allowed", "That widget needs a new KPI. Create the KPI first, then add the widget.")
            layout = next_position([w.body.layout_configuration for w in page.widgets if w.body.layout_configuration],
                                   proposed.body.visualization_type)
            body = proposed.body.model_copy(update={"layout_configuration": layout})
            wid = uuid.uuid4()
            page.widgets.append(DocWidget(id=wid, body=body))
            return f"Add {body.visualization_type.replace('_', ' ')} '{body.title}' to {page.name}", body.title, [wid], False
        if a == "add_filter":
            if not c.filter:
                raise _Reject("invalid_change", "add_filter needs a filter description.")
            pf = self.resolver.resolve_filter(wc, c.filter)
            if len(doc.filters) >= 50:
                raise _Reject("too_many_filters", "The dashboard already has the maximum number of filters.")
            doc.filters.append(DocFilter(**pf.model_dump()))
            return f"Add filter '{pf.title}'", None, [], False
        if a == "add_page":
            name = (c.title or "").strip()
            if not name:
                raise _Reject("invalid_change", "A page needs a name.")
            if len(doc.pages) >= MAX_PAGES:
                raise _Reject("too_many_pages", "The dashboard already has the maximum number of pages.")
            doc.pages.append(DocPage(id=uuid.uuid4(), name=name[:120], widgets=[]))
            return f"Add page '{name[:120]}'", None, [], False
        if a == "rename_page":
            page = self._page(doc, c.page, prefs)
            name = (c.title or "").strip()
            if not name:
                raise _Reject("invalid_change", "A page needs a name.")
            old, page.name = page.name, name[:120]
            return f"Rename page '{old}' to '{page.name}'", None, [], False
        if a == "remove_page":
            page = self._page(doc, c.page, prefs)
            if len(doc.pages) == 1:
                raise _Reject("last_page", "A dashboard needs at least one page.")
            doc.pages = [p for p in doc.pages if p.id != page.id]
            doc.filters = [f for f in doc.filters if f.page_id != page.id and f.widget_id not in {w.id for w in page.widgets}]
            return f"Remove page '{page.name}' and its {len(page.widgets)} widget(s)", None, [], True
        page, w = self._widget(doc, c.widget, wrefs)
        title = w.body.title
        if a == "remove_widget":
            page.widgets = [x for x in page.widgets if x.id != w.id]
            doc.filters = [f for f in doc.filters if f.widget_id != w.id]
            return f"Remove widget '{title}'", title, [], True
        if a == "rename_widget":
            new = (c.title or "").strip()
            if not new:
                raise _Reject("invalid_change", "A widget needs a title.")
            w.body = self._rebuild(w.body, title=new[:160])
            return f"Rename '{title}' to '{w.body.title}'", w.body.title, [], False
        if a == "change_visualization":
            if c.visualization is None:
                raise _Reject("invalid_change", "Which chart type should it become?")
            src = w.body.source_definition
            if (isinstance(src, KPISource) or c.visualization == "kpi") and not (
                isinstance(src, KPISource) and c.visualization == "kpi"
            ):
                raise _Reject("incompatible_type", "KPI cards and charts use different data; nothing was converted.")
            w.body = self._rebuild(w.body, visualization_type=c.visualization)
            return f"Change '{title}' to {c.visualization.replace('_', ' ')}", title, [w.id], False
        if a in ("set_sorting", "set_limit"):
            if not isinstance(w.body.source_definition, AggregationSource):
                raise _Reject("not_applicable", "Sorting and limits apply to charts and summary tables only.")
            upd: dict[str, Any] = {}
            if a == "set_sorting":
                if c.sort_by is None and c.sort_dir is None:
                    raise _Reject("invalid_change", "Say what to sort by and in which direction.")
                upd = {k: v for k, v in (("sort_by", c.sort_by), ("sort_dir", c.sort_dir)) if v}
            elif c.limit is None:
                raise _Reject("invalid_change", "Say how many items to show.")
            else:
                upd = {"limit": c.limit}
            w.body = self._rebuild(w.body, source=upd)
            what = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in upd.items())
            return f"Set {what} on '{title}'", title, [w.id], False
        raise _Reject("unsupported_action", "That action is not supported.")
