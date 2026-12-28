"""Dashboard results, refresh, widget details and traceability.

Each request creates one `DashboardQueryService`, so a worksheet's dataset is loaded once and shared
by every widget that reads it. A failing widget never fails the dashboard: it is reported per widget.
"""

import uuid
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.models.dashboard import DashboardWidget
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.types import DATE_TYPES
from app.modules.dashboard_engine.filters import (
    IncompatibleFilterError,
    validate_selection,
)
from app.modules.dashboard_engine.schemas.api import (
    DashboardFilter,
    DashboardResults,
    DashboardWarning,
    ResultsRequest,
    WidgetPreviewRequest,
    WidgetResult,
    WidgetResultsRequest,
    WidgetTrace,
)
from app.modules.dashboard_engine.schemas.builder import EvaluateRequest
from app.modules.dashboard_engine.schemas.selection import DrillState, FilterSelection
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.services.query_service import (
    DashboardQueryService,
    WidgetSpec,
)
from app.modules.dashboard_engine.validators.widget_validator import (
    column_of,
)
from app.repositories.dashboard_repository import DashboardRepository
from app.services.worksheet_service import WorksheetService

FAILED = ("error", "unavailable")


class DashboardResultsService:
    def __init__(
        self, ctx: BIContext, dashboards: DashboardService, repo: DashboardRepository,
        worksheet_service: WorksheetService,
    ) -> None:
        self.ctx, self.dashboards, self.repo, self.worksheet_service = ctx, dashboards, repo, worksheet_service

    def _query(self, project_id: uuid.UUID | None = None) -> DashboardQueryService:
        return DashboardQueryService(self.ctx, self.worksheet_service, project_id)

    def _check_selections(self, sels: list[FilterSelection], project_id: uuid.UUID) -> None:
        """Runtime selections must name a real column of a worksheet in this project, with a fitting value."""
        for sel in sels:
            try:
                ws = self.ctx.worksheet(sel.worksheet_id)
            except NotFoundError as exc:
                raise IncompatibleFilterError("A filter refers to a worksheet that no longer exists.") from exc
            if ws.data_source.project_id != project_id:
                raise IncompatibleFilterError("A filter's worksheet does not belong to this dashboard's project.")
            validate_selection(ws, sel)

    # ------------------------------------------------------------------ filters ----------
    def _check_filter(self, flt: DashboardFilter | None, project_id: uuid.UUID, widgets: list[DashboardWidget]) -> None:
        """A dashboard filter is accepted only if it is valid for a worksheet this dashboard reads."""
        if flt is None:
            return
        if flt.worksheet_id not in {w.source_worksheet_id for w in widgets if w.source_worksheet_id}:
            raise IncompatibleFilterError("No widget on this dashboard reads the worksheet this filter belongs to.")
        try:
            ws = self.ctx.worksheet(flt.worksheet_id)
        except NotFoundError as exc:
            raise IncompatibleFilterError("The filter's worksheet no longer exists.") from exc
        if ws.data_source.project_id != project_id:
            raise IncompatibleFilterError("The filter's worksheet does not belong to this dashboard's project.")
        col = column_of(ws, flt.field)
        if col is None:
            raise IncompatibleFilterError("The filter field is not a column of that worksheet.")
        if col.inferred_type in DATE_TYPES:
            raise IncompatibleFilterError("Date fields cannot be used as a click filter; filter by a category field.")

    # ------------------------------------------------------------------ dashboard --------
    def results(self, dashboard_id: uuid.UUID, req: ResultsRequest, *, refresh: bool = False) -> DashboardResults:
        d = self.repo.get(dashboard_id)
        if d is None:
            raise NotFoundError(f"Dashboard {dashboard_id} was not found.")
        all_widgets = [w for p in d.pages for w in p.widgets]
        if req.page_id is not None:
            page = next((p for p in d.pages if p.id == req.page_id), None)
            if page is None:
                raise NotFoundError(f"Page {req.page_id} was not found in this dashboard.")
            widgets = list(page.widgets)
        else:
            widgets = all_widgets
        self._check_filter(req.filter, d.project_id, all_widgets)
        self._check_selections(req.selections, d.project_id)
        q = self._query(d.project_id)
        drills = {x.widget_id: x for x in req.drills}
        results = [
            q.compute(
                WidgetSpec.from_model(w), req.filter,
                WidgetResultsRequest(selections=req.selections, drill=drills.get(w.id)),
            )
            for w in widgets
        ]
        now = datetime.now(UTC)
        refreshed: datetime | None = None
        # Only claim a refresh when every widget could actually be calculated.
        if refresh and req.filter is None and not req.selections and req.page_id is None and all(r.status not in FAILED for r in results):
            d.last_refreshed_at = refreshed = now
            self.repo.commit()
        summary: dict[str, int] = {}
        for r in results:
            summary[r.status] = summary.get(r.status, 0) + 1
        return DashboardResults(
            dashboard_id=d.id, page_id=req.page_id, widgets=results, warnings=self._warnings(results),
            filter=req.filter, calculated_at=now, refreshed_at=refreshed, summary=summary,
        )

    @staticmethod
    def _warnings(results: list[WidgetResult]) -> list[DashboardWarning]:
        out: list[DashboardWarning] = []
        for r in results:
            if r.status in FAILED:
                out.append(DashboardWarning(
                    widget_id=r.widget_id, widget_title=r.title, severity="error", code=r.status,
                    message=r.message or "This widget could not be calculated.",
                ))
            for w in r.warnings:
                out.append(DashboardWarning(
                    widget_id=r.widget_id, widget_title=r.title, severity="warning", code=w.code, message=w.message
                ))
        return out

    # ------------------------------------------------------------------ widget -----------
    def widget_results(self, widget_id: uuid.UUID, req: WidgetResultsRequest) -> WidgetResult:
        w = self.dashboards.widget_model(widget_id)
        d = self.repo.get(w.page.dashboard_id)
        assert d is not None
        self._check_filter(req.filter, d.project_id, [x for p in d.pages for x in p.widgets])
        self._check_selections(req.selections, d.project_id)
        return self._query(d.project_id).compute(WidgetSpec.from_model(w), req.filter, req)

    def widget_trace(self, widget_id: uuid.UUID) -> WidgetTrace:
        w = self.dashboards.widget_model(widget_id)
        r = self._query(w.page.dashboard.project_id).compute(WidgetSpec.from_model(w))
        return WidgetTrace(
            widget_id=w.id, title=w.title, visualization_type=w.visualization_type, source=r.source,
            source_definition=WidgetSpec.from_model(w).source, calculations=r.calculations,
            warnings=r.warnings, status=r.status, calculated_at=r.calculated_at,
        )

    def preview_widget(self, req: WidgetPreviewRequest) -> WidgetResult:
        resolved = self.dashboards.validator.validate(req.widget, req.project_id)
        body = resolved.body
        spec = WidgetSpec(
            id=uuid.uuid4(), title=body.title, visualization=body.visualization_type, source=body.source_definition,
            configuration=body.configuration, worksheet_id=resolved.worksheet.id,
        )
        return self._query(req.project_id).compute(spec)

    def evaluate(self, req: EvaluateRequest) -> list[WidgetResult]:
        """Calculate unsaved widgets (edit mode, preview) with runtime filters and drill. Stores nothing."""
        self._check_selections(req.selections, req.project_id)
        q = self._query(req.project_id)
        drills: dict[uuid.UUID, DrillState] = {x.widget_id: x for x in req.drills}
        out: list[WidgetResult] = []
        for ew in req.widgets:
            body = ew.body
            spec = WidgetSpec(
                id=ew.id, title=body.title, visualization=body.visualization_type, source=body.source_definition,
                configuration=body.configuration, worksheet_id=body.source_worksheet_id, page_id=ew.page_id,
            )
            opts = (ew.opts or WidgetResultsRequest()).model_copy(
                update={"selections": req.selections, "drill": drills.get(ew.id)}
            )
            out.append(q.compute(spec, None, opts))
        return out
