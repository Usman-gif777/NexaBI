"""Turns an untrusted AI proposal into validated NexaBI objects, and re-validates drafts coming back from a client.

Order of checks for every widget (a failure at any step becomes an issue; nothing is guessed or substituted):
  1 schema (types, enums, widget type from the closed list) -> 2 worksheet alias -> 3 column aliases and that they
  belong to the widget's worksheet -> 4 aggregation allowed for the column's type -> 5 existing `WidgetBody`
  rules (pie = 1 measure, chart needs a dimension ...) -> 6 the existing `WidgetValidator` (project ownership,
  worksheet/column existence, date grain, chart-vs-data recommendation rules, drill, ordering) -> 7 KPI
  definitions through the BI engine's `validate_kpi`.
"""

import uuid
from typing import Any

from pydantic import ValidationError

from app.ai.dashboard_schemas import (
    AIIssue,
    DashboardDraft,
    ProposedFilter,
    ProposedPage,
    ProposedWidget,
)
from app.ai.spec import AIFilter, AIKpi, AIWidget, DashboardGenerationSpec
from app.ai.workbook_context import ColumnEntry, WorkbookContext
from app.core.exceptions import AppError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.aggregations import normalize
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.schemas.common import AggSpec, FieldRef
from app.modules.bi_engine.schemas.requests import AggregationKPI, KPIBody, RatioKPI
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.validators.definitions import validate_kpi
from app.modules.dashboard_engine.filters import FILTER_TYPE_KIND, allowed_kinds
from app.modules.dashboard_engine.layouts.engine import layout_widgets
from app.modules.dashboard_engine.schemas.builder import FilterDefinitionBody
from app.modules.dashboard_engine.schemas.config import (
    AggregationSource,
    KPISource,
    MeasureSpec,
    NumberFormat,
    RecordsSource,
    WidgetBody,
    WidgetConfiguration,
)
from app.modules.dashboard_engine.validators.widget_validator import (
    InvalidWidgetError,
    WidgetValidator,
    column_of,
    measure_label,
)

AI_KPI_SUFFIX = " (AI)"


def _schema_message(exc: ValidationError) -> str:
    """Only where it failed and our own rule text: never echo the model's values."""
    parts = []
    for e in exc.errors()[:3]:
        loc = ".".join(str(p) for p in e["loc"]) or "widget"
        msg = e["msg"].removeprefix("Value error, ") if e["type"] == "value_error" else e["type"].replace("_", " ")
        parts.append(f"{loc}: {msg}")
    return "; ".join(parts)


def _issue(code: str, message: str, *, page: int | None = None, widget: int | None = None, title: str | None = None,
           severity: str = "error") -> AIIssue:
    return AIIssue(severity=severity, code=code, message=message, page_index=page, widget_index=widget,  # type: ignore[arg-type]
                   widget_title=title)


class _Reject(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


class SpecResolver:
    def __init__(self, ctx: BIContext, validator: WidgetValidator, project_id: uuid.UUID) -> None:
        self.ctx, self.validator, self.project_id = ctx, validator, project_id

    # ------------------------------------------------------------------ helpers ----------
    def _agg_allowed(self, entry: ColumnEntry, aggregation: str) -> None:
        try:
            op = normalize(aggregation)
        except CalculationError as exc:
            raise _Reject("unsupported_aggregation", exc.message) from exc
        offered = set()
        for a in entry.aggregations:
            try:
                offered.add(normalize(a))
            except CalculationError:
                continue
        if op not in offered:
            raise _Reject(
                "unsupported_aggregation",
                f"'{aggregation}' is not available for '{entry.name}' (a {entry.data_type} field).",
            )

    def _column(self, wc: WorkbookContext, ref: str | None, ws_ref: str, what: str) -> ColumnEntry:
        if not ref:
            raise _Reject("missing_field", f"The {what} field is missing.")
        entry = wc.columns.get(ref)
        if entry is None:
            raise _Reject("unknown_column", f"The {what} refers to a column that does not exist in the workbook.")
        if entry.worksheet_ref != ws_ref:
            raise _Reject("column_wrong_worksheet", f"The {what} column '{entry.name}' is on a different worksheet.")
        return entry

    def _worksheet(self, wc: WorkbookContext, ref: str | None) -> tuple[str, Worksheet]:
        if ref is None and len(wc.worksheets) == 1:
            ref = next(iter(wc.worksheets))
        if ref is None:
            raise _Reject("missing_worksheet", "The widget does not say which worksheet it reads.")
        wid = wc.worksheets.get(ref)
        if wid is None:
            raise _Reject("unknown_worksheet", "The widget refers to a worksheet that does not exist.")
        try:
            return ref, self.validator.worksheet_for_project(wid, self.project_id)
        except InvalidWidgetError as exc:
            raise _Reject("unknown_worksheet", exc.message) from exc

    # ------------------------------------------------------------------ KPI -------------
    def _kpi(self, wc: WorkbookContext, aw: AIWidget, ws_ref: str, ws: Worksheet) -> ProposedWidget:
        k: AIKpi | None = aw.kpi
        if k is None:
            raise _Reject("missing_kpi", "A KPI card needs a KPI definition.")
        notes: list[str] = []
        if k.existing_kpi:
            entry = wc.kpis.get(k.existing_kpi)
            if entry is None:
                raise _Reject("unknown_kpi", "The widget refers to a saved KPI that does not exist.")
            if entry.worksheet_ref != ws_ref:
                raise _Reject("kpi_wrong_worksheet", f"The saved KPI '{entry.name}' belongs to a different worksheet.")
            body = WidgetBody(
                title=aw.title, description=aw.description, visualization_type="kpi", source_worksheet_id=ws.id,
                source_definition=KPISource(kpi_id=entry.kpi_id),
            )
            resolved = self.validator.validate(body, self.project_id)
            return ProposedWidget(
                visualization_type="kpi", title=aw.title, worksheet_id=ws.id, body=resolved.body,
                summary=f"Saved KPI '{entry.name}'.",
            )
        if k.calculation == "aggregation":
            if not k.aggregation:
                raise _Reject("missing_aggregation", "The KPI needs an aggregation.")
            if k.format == "percentage":
                raise _Reject(
                    "percentage_needs_ratio",
                    "A percentage KPI needs an explicit numerator and denominator; it cannot be a single aggregation.",
                )
            col = self._column(wc, k.field, ws_ref, "KPI") if (k.field or normalize(k.aggregation) != "count") else None
            if col is not None:
                self._agg_allowed(col, k.aggregation)
            cfg: AggregationKPI | RatioKPI = AggregationKPI(
                value=AggSpec(field=FieldRef(id=col.column_id) if col else None, aggregation=k.aggregation)  # type: ignore[arg-type]
            )
            summary = f"{k.aggregation.upper()} of {col.name if col else 'records'}."
        else:
            for part in ("numerator_field", "numerator_aggregation", "denominator_field", "denominator_aggregation"):
                if not getattr(k, part):
                    raise _Reject(
                        "ratio_not_explicit",
                        "A ratio KPI must name its numerator and denominator field and aggregation explicitly; "
                        "ask the user to confirm the definition.",
                    )
            num = self._column(wc, k.numerator_field, ws_ref, "numerator")
            den = self._column(wc, k.denominator_field, ws_ref, "denominator")
            self._agg_allowed(num, k.numerator_aggregation)  # type: ignore[arg-type]
            self._agg_allowed(den, k.denominator_aggregation)  # type: ignore[arg-type]
            cfg = RatioKPI(
                numerator=AggSpec(field=FieldRef(id=num.column_id), aggregation=k.numerator_aggregation),  # type: ignore[arg-type]
                denominator=AggSpec(field=FieldRef(id=den.column_id), aggregation=k.denominator_aggregation),  # type: ignore[arg-type]
                multiplier=k.multiplier,
            )
            summary = (
                f"{k.numerator_aggregation.upper()} of {num.name} / {k.denominator_aggregation.upper()} of {den.name}"  # type: ignore[union-attr]
                f"{' x 100' if k.multiplier == 100 else ''}."
            )
            notes.append("Ratio KPI defined by the AI from your request: confirm the numerator and denominator.")
        try:
            validate_kpi(self.ctx.loader.schema_only(ws), cfg)
        except (CalculationError, AppError) as exc:
            raise _Reject("invalid_kpi", exc.message) from exc
        name = aw.title
        existing = {x.name.casefold(): x for x in self.ctx.bi.list_kpis(ws.id)}
        clash = existing.get(name.casefold())
        if clash is not None:
            if clash.configuration == cfg.model_dump(mode="json"):
                # Same definition already saved: reuse it rather than creating a duplicate.
                body = WidgetBody(
                    title=aw.title, description=aw.description, visualization_type="kpi",
                    source_worksheet_id=ws.id, source_definition=KPISource(kpi_id=clash.id),
                )
                return ProposedWidget(
                    visualization_type="kpi", title=aw.title, worksheet_id=ws.id,
                    body=self.validator.validate(body, self.project_id).body,
                    summary=summary, notes=[f"Reuses your saved KPI '{clash.name}' (same definition)."],
                )
            name = f"{aw.title}{AI_KPI_SUFFIX}"
            notes.append(f"A KPI named '{aw.title}' already exists with a different definition; this one will be saved as '{name}'.")
        try:
            kb = KPIBody(name=name, description=aw.description or None, format_type=k.format, configuration=cfg)
        except ValidationError as exc:
            raise _Reject("invalid_kpi", _schema_message(exc)) from exc
        return ProposedWidget(
            visualization_type="kpi", title=aw.title, worksheet_id=ws.id, new_kpi=kb, summary=summary, notes=notes
        )

    # ------------------------------------------------------------------ charts / tables --
    def _aggregation_widget(self, wc: WorkbookContext, aw: AIWidget, ws_ref: str, ws: Worksheet) -> ProposedWidget:
        dim = self._column(wc, aw.dimension, ws_ref, "dimension") if aw.dimension else None
        measures: list[MeasureSpec] = []
        for m in aw.measures:
            col = None
            if m.field:
                col = self._column(wc, m.field, ws_ref, "measure")
                self._agg_allowed(col, m.aggregation)
            elif normalize(m.aggregation) != "count":
                raise _Reject("missing_field", f"{m.aggregation.upper()} needs a field.")
            measures.append(MeasureSpec(
                field=FieldRef(id=col.column_id) if col else None, aggregation=m.aggregation, label=m.label
            ))
        if not measures:
            raise _Reject("missing_measure", "The widget needs at least one measure.")
        try:
            body = WidgetBody(
                title=aw.title, description=aw.description, visualization_type=aw.widget_type,
                source_worksheet_id=ws.id,
                source_definition=AggregationSource(
                    measures=measures, dimension=FieldRef(id=dim.column_id) if dim else None,
                    date_grain=aw.date_grain, sort_by=aw.sort_by, sort_dir=aw.sort_dir, limit=aw.limit,
                ),
                configuration=WidgetConfiguration(number_format=self._number_format(aw)),
            )
        except ValidationError as exc:
            raise _Reject("invalid_widget", _schema_message(exc)) from exc
        resolved = self.validator.validate(body, self.project_id)
        labels = ", ".join(measure_label(self.ctx, ws, m) for m in measures)
        summary = f"{labels}{f' by {dim.name}' if dim else ''} ({aw.widget_type.replace('_', ' ')})."
        return ProposedWidget(
            visualization_type=aw.widget_type, title=aw.title, worksheet_id=ws.id, body=resolved.body, summary=summary
        )

    def _records_widget(self, wc: WorkbookContext, aw: AIWidget, ws_ref: str, ws: Worksheet) -> ProposedWidget:
        cols = [self._column(wc, c, ws_ref, "table column") for c in aw.columns]
        body = WidgetBody(
            title=aw.title, description=aw.description, visualization_type="table", source_worksheet_id=ws.id,
            source_definition=RecordsSource(column_ids=[c.column_id for c in cols]),
        )
        resolved = self.validator.validate(body, self.project_id)
        return ProposedWidget(
            visualization_type="table", title=aw.title, worksheet_id=ws.id, body=resolved.body,
            summary=f"Records table of {', '.join(c.name for c in cols)}.",
        )

    @staticmethod
    def _number_format(aw: AIWidget) -> NumberFormat:
        nf = aw.number_format
        if nf is None:
            return NumberFormat()
        return NumberFormat(style=nf.style, decimals=nf.decimals, currency=nf.currency)

    # ------------------------------------------------------------------ one widget -------
    def resolve_widget(self, wc: WorkbookContext, raw: dict[str, Any]) -> ProposedWidget:
        try:
            aw = AIWidget.model_validate(raw)
        except ValidationError as exc:
            raise _Reject("invalid_widget_spec", _schema_message(exc)) from exc
        try:
            ws_ref, ws = self._worksheet(wc, aw.worksheet)
            if aw.widget_type == "kpi":
                return self._kpi(wc, aw, ws_ref, ws)
            if aw.widget_type == "table" and aw.columns and not aw.measures:
                return self._records_widget(wc, aw, ws_ref, ws)
            return self._aggregation_widget(wc, aw, ws_ref, ws)
        except InvalidWidgetError as exc:
            raise _Reject("invalid_widget", exc.message) from exc
        except AppError as exc:
            raise _Reject("invalid_widget", exc.message) from exc
        except ValidationError as exc:
            raise _Reject("invalid_widget", _schema_message(exc)) from exc

    def resolve_filter(self, wc: WorkbookContext, raw: dict[str, Any]) -> ProposedFilter:
        try:
            af = AIFilter.model_validate(raw)
        except ValidationError as exc:
            raise _Reject("invalid_filter_spec", _schema_message(exc)) from exc
        ws_ref, ws = self._worksheet(wc, af.worksheet)
        col = self._column(wc, af.column, ws_ref, "filter")
        body = FilterDefinitionBody(
            title=af.title, scope="dashboard", worksheet_id=ws.id, column_id=col.column_id, filter_type=af.filter_type
        )
        self.check_filter(body)
        return ProposedFilter(**body.model_dump())

    def check_filter(self, body: FilterDefinitionBody) -> None:
        try:
            ws = self.validator.worksheet_for_project(body.worksheet_id, self.project_id)
        except InvalidWidgetError as exc:
            raise _Reject("invalid_filter", f"Filter '{body.title}': {exc.message}") from exc
        col = column_of(ws, FieldRef(id=body.column_id))
        if col is None:
            raise _Reject("invalid_filter", f"Filter '{body.title}': the column is not part of the worksheet.")
        if FILTER_TYPE_KIND[body.filter_type] not in allowed_kinds(col.inferred_type):
            raise _Reject(
                "invalid_filter",
                f"Filter '{body.title}': a {body.filter_type.replace('_', ' ')} filter does not fit "
                f"'{col.display_name}' ({col.inferred_type}).",
            )

    # ------------------------------------------------------------------ whole spec -------
    def resolve_spec(
        self, wc: WorkbookContext, spec: DashboardGenerationSpec
    ) -> tuple[list[ProposedPage], list[ProposedFilter], list[AIIssue]]:
        issues: list[AIIssue] = []
        pages: list[ProposedPage] = []
        for pi, ap in enumerate(spec.pages):
            widgets: list[ProposedWidget] = []
            for wi, raw in enumerate(ap.widgets):
                title = raw.get("title") if isinstance(raw.get("title"), str) else None
                try:
                    widgets.append(self.resolve_widget(wc, raw))
                except _Reject as rej:
                    issues.append(_issue(rej.code, rej.message, page=pi, widget=wi, title=title))
            if widgets:
                pages.append(ProposedPage(name=ap.name.strip() or f"Page {pi + 1}", description=ap.description, widgets=widgets))
            else:
                issues.append(_issue("empty_page", f"Page '{ap.name}' has no valid widgets and was left out.", page=pi,
                                     severity="warning"))
        filters: list[ProposedFilter] = []
        for fi, raw in enumerate(spec.filters):
            try:
                filters.append(self.resolve_filter(wc, raw))
            except _Reject as rej:
                issues.append(_issue(rej.code, rej.message, severity="warning"))
            except (InvalidWidgetError, AppError) as exc:
                issues.append(_issue("invalid_filter", exc.message, severity="warning"))
        self.apply_layout(pages)
        return pages, filters, issues

    @staticmethod
    def apply_layout(pages: list[ProposedPage]) -> None:
        for page in pages:
            layouts = layout_widgets([w.visualization_type for w in page.widgets], "standard")
            for w, lay in zip(page.widgets, layouts, strict=True):
                if w.body is not None:
                    w.body = w.body.model_copy(update={"layout_configuration": lay})
                w.layout = lay

    # ------------------------------------------------------------------ client drafts ----
    def revalidate_draft(self, draft: DashboardDraft) -> list[AIIssue]:
        """A draft posted back by a client is untrusted: check ownership, existence, types and KPI definitions
        again with the same rules as generation."""
        issues: list[AIIssue] = []
        for pi, page in enumerate(draft.pages):
            for wi, w in enumerate(page.widgets):
                try:
                    if (w.body is None) == (w.new_kpi is None):
                        raise _Reject("invalid_widget", "A widget must have either a body or a new KPI definition.")
                    if w.body is not None:
                        self.validator.validate(w.body, self.project_id)
                        if w.body.source_worksheet_id not in (None, w.worksheet_id):
                            raise _Reject("invalid_widget", "The widget's worksheet does not match.")
                    else:
                        assert w.new_kpi is not None
                        ws = self.validator.worksheet_for_project(w.worksheet_id, self.project_id)
                        if w.visualization_type != "kpi":
                            raise _Reject("invalid_widget", "A new KPI definition can only be shown as a KPI card.")
                        validate_kpi(self.ctx.loader.schema_only(ws), w.new_kpi.configuration)
                except _Reject as rej:
                    issues.append(_issue(rej.code, rej.message, page=pi, widget=wi, title=w.title))
                except (InvalidWidgetError, CalculationError, AppError) as exc:
                    issues.append(_issue("invalid_widget", exc.message, page=pi, widget=wi, title=w.title))
        for f in draft.filters:
            try:
                self.check_filter(f)
            except _Reject as rej:
                issues.append(_issue(rej.code, rej.message, severity="warning"))
        return issues
