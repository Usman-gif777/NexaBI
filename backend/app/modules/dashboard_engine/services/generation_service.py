"""Visualization Recommendation + Dashboard Generation services.

Everything is deterministic: selections in, plan out. No AI, no column-name heuristics. A plan is
validated against real worksheets and Phase 3 definitions before it is persisted.
"""

import uuid
from datetime import UTC, datetime

from pydantic import TypeAdapter

from app.core.exceptions import AppError, NotFoundError
from app.models.dashboard import Dashboard, DashboardPage
from app.models.worksheet import Worksheet
from app.modules.bi_engine.aggregations import normalize
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.schemas.common import FieldRef
from app.modules.bi_engine.schemas.requests import KPIConfig
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.types import DATE_TYPES
from app.modules.bi_engine.validators.definitions import validate_kpi
from app.modules.dashboard_engine.layouts.engine import layout_widgets
from app.modules.dashboard_engine.recommendations.engine import (
    ADDITIVE,
    SMALL_CATEGORY_MAX,
    MeasureInfo,
    RecContext,
    default_date_grain,
    recommend,
)
from app.modules.dashboard_engine.schemas.api import (
    ChartPlanItem,
    DashboardPlan,
    DashboardRead,
    GenerateRequest,
    PlannedPage,
    PlannedWidget,
    RecommendationRequest,
    RecommendationResponse,
)
from app.modules.dashboard_engine.schemas.config import (
    AggregationSource,
    KPISource,
    MeasureSpec,
    WidgetBody,
    WidgetConfiguration,
    widget_type_for,
)
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.validators.widget_validator import (
    CATEGORICAL_TYPES,
    InvalidWidgetError,
    column_of,
    measure_is_numeric,
    measure_label,
)
from app.repositories.dashboard_repository import DashboardRepository

_KPI_CONFIG: TypeAdapter[KPIConfig] = TypeAdapter(KPIConfig)
FIRST_PAGE_CHARTS = 4
CHARTS_PER_PAGE = 6
MAX_AUTO_CHARTS = 12
DEFAULT_LIMITS: dict[str, int] = {"bar": 12, "horizontal_bar": 20, "pie": 12, "donut": 12, "scatter": 50, "table": 50}


def _rec_context(
    ctx: BIContext, ws: Worksheet, purpose: str, dimension: FieldRef | None, measures: list[MeasureSpec]
) -> tuple[RecContext, str | None]:
    dim_type: str | None = None
    dim_name: str | None = None
    n: int | None = None
    grain: str | None = None
    if dimension is not None:
        col = column_of(ws, dimension)
        if col is None:
            raise InvalidWidgetError("The dimension must be a column of the source worksheet.")
        dim_type, dim_name = col.inferred_type, col.display_name
        if dim_type in DATE_TYPES:
            grain = default_date_grain(
                col.profile.min_value if col.profile else None, col.profile.max_value if col.profile else None
            )
        else:
            n = col.profile.distinct_count if col.profile else None
    rc = RecContext(
        purpose=purpose,  # type: ignore[arg-type]
        dimension_name=dim_name, dimension_type=dim_type, category_count=n,
        measures=[
            MeasureInfo(measure_label(ctx, ws, m), measure_is_numeric(ws, m), normalize(m.aggregation))
            for m in measures
        ],
    )
    return rc, grain


class RecommendationService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def recommend(self, req: RecommendationRequest) -> RecommendationResponse:
        ws = self.ctx.worksheet(req.worksheet_id)
        rc, grain = _rec_context(self.ctx, ws, req.purpose, req.dimension, req.measures)
        out = recommend(rc)
        out.default_date_grain = grain
        return out


class GenerationService:
    def __init__(self, ctx: BIContext, dashboards: DashboardService, repo: DashboardRepository) -> None:
        self.ctx, self.dashboards, self.repo = ctx, dashboards, repo
        self.validator = dashboards.validator

    # ------------------------------------------------------------------ planning ---------
    def _kpi_bodies(self, ws: Worksheet, kpi_ids: list[uuid.UUID]) -> list[PlannedWidget]:
        out: list[PlannedWidget] = []
        schema = self.ctx.loader.schema_only(ws)
        for kid in dict.fromkeys(kpi_ids):
            kpi = self.ctx.bi.get_kpi(kid)
            if kpi is None:
                raise InvalidWidgetError("A selected KPI does not exist.")
            if kpi.worksheet_id != ws.id:
                raise InvalidWidgetError(
                    f"KPI '{kpi.name}' belongs to a different worksheet than the dashboard's data scope."
                )
            try:
                validate_kpi(schema, _KPI_CONFIG.validate_python(kpi.configuration))
            except (CalculationError, AppError) as exc:
                raise InvalidWidgetError(f"KPI '{kpi.name}' cannot be used: {exc.message}") from exc
            out.append(PlannedWidget(
                body=WidgetBody(
                    title=kpi.name, visualization_type="kpi", source_worksheet_id=ws.id,
                    source_definition=KPISource(kpi_id=kid),
                ),
                reason=f"KPI card for the saved {kpi.calculation_type} KPI '{kpi.name}'.",
            ))
        return out

    def _chart_body(self, ws: Worksheet, item: ChartPlanItem) -> PlannedWidget:
        viz = item.visualization
        if viz == "kpi":
            raise InvalidWidgetError("KPI cards are created from saved KPIs, not from chart plans.")
        if item.dimension is None:
            raise InvalidWidgetError(f"A {viz.replace('_', ' ')} needs a dimension.")
        purpose = item.purpose or {
            "line": "change_over_time", "area": "change_over_time", "pie": "proportions", "donut": "proportions",
            "scatter": "compare_measures", "table": "detailed_records",
        }.get(viz, "compare_categories")
        rc, default_grain = _rec_context(self.ctx, ws, purpose, item.dimension, item.measures)
        is_date = rc.dimension_type in DATE_TYPES
        grain = (item.date_grain or default_grain) if is_date else None
        time_series = viz in ("line", "area")
        sort_by = item.sort_by or ("key" if (time_series or is_date) else "value")
        sort_dir = item.sort_dir or ("asc" if sort_by == "key" else "desc")
        if time_series:
            sort_by, sort_dir = "key", "asc"
        limit = item.limit or (366 if is_date else DEFAULT_LIMITS.get(viz, 20))
        src = AggregationSource(
            measures=item.measures, dimension=item.dimension, date_grain=grain,  # type: ignore[arg-type]
            sort_by=sort_by, sort_dir=sort_dir, limit=min(limit, 1000),  # type: ignore[arg-type]
        )
        labels = " and ".join(m.label or measure_label(self.ctx, ws, m) for m in item.measures) or "records"
        title = item.title or f"{labels} by {rc.dimension_name}"
        why = item.reason
        if why is None and viz != "table":
            why = next((o.reason for o in recommend(rc).options if o.visualization == viz), None)
        return PlannedWidget(
            body=WidgetBody(
                title=title, visualization_type=viz, source_worksheet_id=ws.id, source_definition=src,
                configuration=WidgetConfiguration(show_labels=viz in ("pie", "donut")),
            ),
            reason=why,
        )

    def _auto_charts(self, ws: Worksheet, req: GenerateRequest) -> tuple[list[ChartPlanItem], list[str]]:
        """Deterministic plan: every selected dimension x up to three selected measures."""
        items: list[ChartPlanItem] = []
        notes: list[str] = []
        measures = req.measures
        if req.dimensions and not measures:
            notes.append("No measures were selected, so no charts were planned. Select a measure to chart.")
        first_cat: FieldRef | None = None
        for dim in req.dimensions:
            col = column_of(ws, dim)
            if col is None:
                raise InvalidWidgetError("A selected dimension is not a column of the worksheet.")
            if col.inferred_type in DATE_TYPES:
                for m in measures[:3]:
                    items.append(ChartPlanItem(visualization="line", purpose="change_over_time", dimension=dim, measures=[m]))
            elif col.inferred_type in CATEGORICAL_TYPES:
                first_cat = first_cat or dim
                for m in measures[:3]:
                    rc, _ = _rec_context(self.ctx, ws, "compare_categories", dim, [m])
                    best = recommend(rc).recommended
                    if best:
                        items.append(ChartPlanItem(visualization=best, purpose="compare_categories", dimension=dim, measures=[m]))
            else:
                notes.append(f"'{col.display_name}' has type '{col.inferred_type}' and cannot be charted as a dimension.")
        if first_cat is not None and measures:
            rc, _ = _rec_context(self.ctx, ws, "proportions", first_cat, [measures[0]])
            n = rc.category_count
            if n is not None and 2 <= n <= SMALL_CATEGORY_MAX and measures[0].aggregation in ADDITIVE | {"count"}:
                items.append(ChartPlanItem(visualization="donut", purpose="proportions", dimension=first_cat, measures=[measures[0]]))
            if len(measures) >= 2:
                items.append(ChartPlanItem(
                    visualization="scatter", purpose="compare_measures", dimension=first_cat, measures=measures[:2]
                ))
        if len(items) > MAX_AUTO_CHARTS:
            notes.append(f"{len(items)} charts were possible; the first {MAX_AUTO_CHARTS} were planned.")
            items = items[:MAX_AUTO_CHARTS]
        return items, notes

    def plan(self, req: GenerateRequest) -> DashboardPlan:
        if self.dashboards.projects.get(req.project_id) is None:
            raise NotFoundError(f"Project {req.project_id} was not found.")
        ws = self.validator.worksheet_for_project(req.worksheet_id, req.project_id)
        if ws.status != "processed":
            raise InvalidWidgetError(f"The worksheet is {ws.status}; there is no data to build a dashboard from.")
        warnings: list[str] = [w.message for w in self.ctx.loader.warnings_for(ws)]
        kpis = self._kpi_bodies(ws, req.kpi_ids)
        if req.charts is None:
            chart_items, notes = self._auto_charts(ws, req)
            warnings.extend(notes)
        else:
            chart_items = req.charts
        charts = [self._chart_body(ws, c) for c in chart_items]
        planned = [*kpis, *charts]
        if not planned:
            raise InvalidWidgetError("Select at least one KPI or chart to generate a dashboard.")
        for p in planned:
            resolved = self.validator.validate(p.body, req.project_id)
            if p.body.visualization_type != "kpi":
                rc, _ = _rec_context(
                    self.ctx, ws, self.validator.purpose_for(p.body), p.body.source_definition.dimension,  # type: ignore[union-attr]
                    p.body.source_definition.measures,  # type: ignore[union-attr]
                )
                for o in recommend(rc).options:
                    if o.visualization == p.body.visualization_type:
                        warnings.extend(f"{p.body.title}: {w}" for w in o.warnings)
            p.body = resolved.body
        pages = self._paginate(kpis, charts, req.layout_preset)
        return DashboardPlan(
            name=req.name, description=req.description, worksheet_id=ws.id, layout_preset=req.layout_preset,
            pages=pages, warnings=list(dict.fromkeys(warnings)),
        )

    @staticmethod
    def _paginate(kpis: list[PlannedWidget], charts: list[PlannedWidget], preset: str) -> list[PlannedPage]:
        """Page 1 'Overview' = KPI cards + the first charts; the rest fill 'Analysis N' pages."""
        groups: list[list[PlannedWidget]] = [[*kpis, *charts[:FIRST_PAGE_CHARTS]]]
        rest = charts[FIRST_PAGE_CHARTS:]
        for i in range(0, len(rest), CHARTS_PER_PAGE):
            groups.append(rest[i : i + CHARTS_PER_PAGE])
        pages: list[PlannedPage] = []
        for i, group in enumerate(groups):
            layouts = layout_widgets([w.body.visualization_type for w in group], preset)  # type: ignore[arg-type]
            for w, lay in zip(group, layouts, strict=True):
                w.body = w.body.model_copy(update={"layout_configuration": lay})
            pages.append(PlannedPage(name="Overview" if i == 0 else f"Analysis {i + 1}", widgets=group))
        return pages

    # ------------------------------------------------------------------ persistence ------
    def generate(self, req: GenerateRequest) -> DashboardRead:
        plan = self.plan(req)
        now = datetime.now(UTC)
        d = Dashboard(
            project_id=req.project_id, name=req.name, description=req.description.strip(),
            generation_config={**req.model_dump(mode="json"), "plan_warnings": plan.warnings},
            last_generated_at=now,
        )
        for i, p in enumerate(plan.pages):
            page = DashboardPage(name=p.name, description=p.description, position=i)
            for j, w in enumerate(p.widgets):
                resolved = self.validator.validate(w.body, req.project_id)
                assert resolved.body.layout_configuration is not None
                widget = self.dashboards.build_widget(resolved, resolved.body.layout_configuration, j)
                widget.widget_type = widget_type_for(resolved.body.visualization_type)
                page.widgets.append(widget)
            d.pages.append(page)
        self.repo.add(d)
        self.repo.commit()
        return self.dashboards.read(d.id)


