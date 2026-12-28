"""Apply a dashboard template to a worksheet using an explicit slot -> column mapping."""

import re
import uuid
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.core.exceptions import AppError, ConflictError
from app.modules.bi_engine.schemas.common import AggSpec, FieldRef
from app.modules.bi_engine.schemas.requests import AggregationKPI, KPIBody, RatioKPI
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.services.kpi_service import KPIService
from app.modules.bi_engine.types import DATE_TYPES, NUMERIC_TYPES
from app.modules.dashboard_engine.recommendations.engine import CATEGORICAL_TYPES
from app.modules.dashboard_engine.schemas.api import (
    ChartPlanItem,
    DashboardRead,
    GenerateRequest,
)
from app.modules.dashboard_engine.schemas.config import MeasureSpec
from app.modules.dashboard_engine.services.generation_service import GenerationService
from app.modules.dashboard_engine.templates.catalog import (
    BY_ID,
    CATALOG,
    Measure,
    Template,
)
from app.modules.dashboard_engine.validators.widget_validator import InvalidWidgetError

KIND_TYPES = {"numeric": NUMERIC_TYPES, "categorical": frozenset(CATEGORICAL_TYPES), "date": DATE_TYPES}


class SlotOut(BaseModel):
    key: str
    label: str
    kind: str
    required: bool
    help: str


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str
    icon: str
    notes: str
    slots: list[SlotOut]
    kpi_count: int
    chart_count: int


class TemplateRequest(BaseModel):
    project_id: uuid.UUID
    worksheet_id: uuid.UUID
    mapping: dict[str, str] = Field(default_factory=dict, description="slot key -> column id")
    name: str | None = Field(default=None, max_length=120)


class PlannedItem(BaseModel):
    kind: str  # kpi | chart
    title: str


class SkippedItem(PlannedItem):
    reason: str


class TemplatePreview(BaseModel):
    template_id: str
    kpis: list[PlannedItem]
    charts: list[PlannedItem]
    skipped: list[SkippedItem]


@dataclass
class _Plan:
    kpis: list  # (title, KPIBody)
    charts: list  # (title, ChartPlanItem)
    skipped: list[SkippedItem]


def _out(t: Template) -> TemplateOut:
    return TemplateOut(
        id=t.id, name=t.name, description=t.description, icon=t.icon, notes=t.notes,
        slots=[SlotOut(key=s.key, label=s.label, kind=s.kind, required=s.required, help=s.help) for s in t.slots],
        kpi_count=len(t.kpis), chart_count=len(t.charts))


class TemplateNotFound(AppError):
    status_code = 404
    code = "template_not_found"


class TemplateService:
    def __init__(self, ctx: BIContext, kpis: KPIService, generation: GenerationService) -> None:
        self.ctx, self.kpis, self.generation = ctx, kpis, generation

    def catalog(self) -> list[TemplateOut]:
        return [_out(t) for t in CATALOG]

    @staticmethod
    def _template(template_id: str) -> Template:
        t = BY_ID.get(template_id)
        if t is None:
            raise TemplateNotFound(f"Template '{template_id}' does not exist.")
        return t

    def _resolve(self, t: Template, req: TemplateRequest):
        ws = self.generation.validator.worksheet_for_project(req.worksheet_id, req.project_id)
        if ws.status != "processed":
            raise ConflictError(f"Worksheet is {ws.status}; it has no data to build a dashboard from.")
        cols = {str(c.id): c for c in ws.columns}
        unknown = [k for k in req.mapping if k not in t.keys]
        if unknown:
            raise InvalidWidgetError(f"Unknown slot(s) for this template: {', '.join(sorted(unknown))}.")
        resolved: dict[str, object] = {}
        for s in t.slots:
            cid = req.mapping.get(s.key)
            if not cid:
                if s.required:
                    raise InvalidWidgetError(f"Choose a column for '{s.label}'.")
                continue
            col = cols.get(cid)
            if col is None:
                raise InvalidWidgetError(f"The column chosen for '{s.label}' is not in this worksheet.")
            if col.inferred_type not in KIND_TYPES[s.kind]:
                raise InvalidWidgetError(
                    f"'{col.display_name}' is a {col.inferred_type} column and cannot fill '{s.label}' ({s.kind}).")
            resolved[s.key] = col
        return ws, resolved

    @staticmethod
    def _fill(text: str, cols: dict) -> str:
        return re.sub(r"\{(\w+)\}", lambda m: cols[m.group(1)].display_name, text)

    @staticmethod
    def _spec(m: Measure, cols: dict) -> AggSpec:
        return AggSpec(field=None if m.slot is None else FieldRef(kind="column", id=str(cols[m.slot].id)),
                       aggregation=m.agg)  # type: ignore[arg-type]

    def _plan(self, t: Template, cols: dict) -> _Plan:
        plan = _Plan([], [], [])
        seen: set[str] = set()
        for k in t.kpis:
            title = self._fill(k.name, cols) if all(n in cols for n in self._slots_in(k.name)) else k.name
            missing = [n for n in k.needs if n not in cols]
            if missing:
                plan.skipped.append(SkippedItem(kind="kpi", title=title, reason=self._why(t, missing)))
                continue
            if title.casefold() in seen:
                continue
            seen.add(title.casefold())
            if k.value is not None:
                cfg = AggregationKPI(value=self._spec(k.value, cols))
            else:
                assert k.numerator is not None and k.denominator is not None
                cfg = RatioKPI(numerator=self._spec(k.numerator, cols), denominator=self._spec(k.denominator, cols),
                               multiplier=k.multiplier)
            plan.kpis.append((title, KPIBody(name=title[:120], format_type=k.fmt, configuration=cfg,  # type: ignore[arg-type]
                                             description=f"From the {t.name} template.")))
        for c in t.charts:
            missing = [n for n in c.needs if n not in cols]
            slots_used = self._slots_in(c.title)
            title = self._fill(c.title, cols) if all(n in cols for n in slots_used) else c.title
            if missing:
                plan.skipped.append(SkippedItem(kind="chart", title=title, reason=self._why(t, missing)))
                continue
            plan.charts.append((title, ChartPlanItem(
                visualization=c.viz,  # type: ignore[arg-type]
                title=title[:160],
                dimension=FieldRef(kind="column", id=str(cols[c.dimension].id)),
                measures=[MeasureSpec(field=None if m.slot is None else FieldRef(kind="column", id=str(cols[m.slot].id)),
                                      aggregation=m.agg) for m in c.measures],  # type: ignore[arg-type]
                limit=c.limit, reason=f"{t.name} template")))
        return plan

    @staticmethod
    def _slots_in(text: str) -> list[str]:
        return re.findall(r"\{(\w+)\}", text)

    @staticmethod
    def _why(t: Template, missing: list[str]) -> str:
        labels = [next(s.label for s in t.slots if s.key == m) for m in missing]
        return "Needs a column for: " + ", ".join(labels) + "."

    def preview(self, template_id: str, req: TemplateRequest) -> TemplatePreview:
        t = self._template(template_id)
        _, cols = self._resolve(t, req)
        plan = self._plan(t, cols)
        return TemplatePreview(template_id=t.id, kpis=[PlannedItem(kind="kpi", title=x[0]) for x in plan.kpis],
                               charts=[PlannedItem(kind="chart", title=x[0]) for x in plan.charts], skipped=plan.skipped)

    def apply(self, template_id: str, req: TemplateRequest) -> DashboardRead:
        t = self._template(template_id)
        ws, cols = self._resolve(t, req)
        plan = self._plan(t, cols)
        if not plan.charts:
            raise InvalidWidgetError("With these columns the template has no chart to draw. Map more slots.")
        created: list[uuid.UUID] = []
        try:
            for _, body in plan.kpis:
                created.append(self._create_kpi(ws, body).id)
            name = (req.name or f"{t.name} - {ws.name}").strip()[:120]
            return self.generation.generate(GenerateRequest(
                project_id=req.project_id, name=name, worksheet_id=req.worksheet_id,
                description=f"Created from the {t.name} template. " + t.notes,
                kpi_ids=created[:12], charts=[c for _, c in plan.charts]))
        except Exception:
            for kid in created:  # compensating cleanup: leave no orphan KPIs behind a failed build
                try:
                    self.kpis.delete(kid)
                except AppError:
                    pass
            raise

    def _create_kpi(self, ws, body: KPIBody):  # type: ignore[no-untyped-def]
        base = body.name
        for n in range(1, 20):
            try:
                return self.kpis.create(ws, body.model_copy(update={"name": base if n == 1 else f"{base} ({n})"}))
            except ConflictError:
                continue
        raise ConflictError(f"Too many KPIs named '{base}' already exist.")
