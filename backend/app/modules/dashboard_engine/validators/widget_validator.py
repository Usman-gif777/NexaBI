"""Semantic validation of a widget against real worksheets and Phase 3 definitions."""

import uuid
from dataclasses import dataclass

from app.core.exceptions import AppError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.aggregations import normalize
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.schemas.common import FieldRef
from app.modules.bi_engine.schemas.requests import AggregateRequest, GroupBy
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.types import DATE_TYPES, NUMERIC_TYPES
from app.modules.bi_engine.validators.definitions import validate_aggregate
from app.modules.dashboard_engine.recommendations.engine import (
    CATEGORICAL_TYPES,
    MeasureInfo,
    RecContext,
    recommend,
)
from app.modules.dashboard_engine.schemas.api import Purpose
from app.modules.dashboard_engine.schemas.config import (
    AggregationSource,
    KPISource,
    MeasureSpec,
    RecordsSource,
    WidgetBody,
)

DRILL_VISUALIZATIONS = ("bar", "horizontal_bar", "pie", "donut", "table")
COUNT_OPS = {"count", "count_distinct", "distinct_count", "count_non_empty"}
AGG_LABELS = {
    "sum": "Sum", "avg": "Average", "average": "Average", "median": "Median", "min": "Min", "max": "Max",
    "count": "Record count", "count_distinct": "Distinct count", "distinct_count": "Distinct count",
    "count_non_empty": "Count non-empty",
}


class InvalidWidgetError(AppError):
    status_code = 422
    code = "invalid_widget"


@dataclass
class ResolvedWidget:
    worksheet: Worksheet
    body: WidgetBody


def column_of(ws: Worksheet, ref: FieldRef):  # type: ignore[no-untyped-def]
    if ref.kind != "column":
        return None
    return next((c for c in ws.columns if str(c.id) == ref.id), None)


def measure_label(ctx: BIContext, ws: Worksheet, spec: MeasureSpec) -> str:
    if spec.label:
        return spec.label
    if spec.field is None:
        return "Record count"
    if spec.field.kind == "column":
        col = column_of(ws, spec.field)
        name = col.display_name if col else spec.field.id
    else:
        m = next((m for m in ctx.bi.list_measures(ws.id) if str(m.id) == spec.field.id), None)
        name = m.name if m else spec.field.id
    return f"{AGG_LABELS.get(spec.aggregation, spec.aggregation)} of {name}"


def measure_is_numeric(ws: Worksheet, spec: MeasureSpec) -> bool:
    op = normalize(spec.aggregation)
    if op in COUNT_OPS:
        return True
    if spec.field is None:
        return False
    if spec.field.kind == "measure":
        return True
    col = column_of(ws, spec.field)
    return bool(col and col.inferred_type in NUMERIC_TYPES)


class WidgetValidator:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def worksheet_for_project(self, worksheet_id: uuid.UUID, project_id: uuid.UUID) -> Worksheet:
        try:
            ws = self.ctx.worksheet(worksheet_id)
        except AppError as exc:
            raise InvalidWidgetError("The source worksheet does not exist.") from exc
        if ws.data_source.project_id != project_id:
            raise InvalidWidgetError("The source worksheet does not belong to this dashboard's project.")
        return ws

    def purpose_for(self, body: WidgetBody) -> Purpose:
        v = body.visualization_type
        if v == "kpi":
            return "single_metric"
        if v == "table":
            return "detailed_records"
        if v in ("line", "area"):
            return "change_over_time"
        if v in ("pie", "donut"):
            return "proportions"
        if v == "scatter":
            return "compare_measures"
        return "compare_categories"

    def validate(self, body: WidgetBody, project_id: uuid.UUID) -> ResolvedWidget:
        src = body.source_definition
        if isinstance(src, KPISource):
            kpi = self.ctx.bi.get_kpi(src.kpi_id)
            if kpi is None:
                raise InvalidWidgetError("The saved KPI does not exist.")
            ws = self.worksheet_for_project(kpi.worksheet_id, project_id)
            if body.source_worksheet_id not in (None, ws.id):
                raise InvalidWidgetError("The KPI belongs to a different worksheet than the one given.")
            return ResolvedWidget(ws, body.model_copy(update={"source_worksheet_id": ws.id}))
        if body.source_worksheet_id is None:
            raise InvalidWidgetError("source_worksheet_id is required for this widget.")
        ws = self.worksheet_for_project(body.source_worksheet_id, project_id)
        if isinstance(src, RecordsSource):
            known = {str(c.id) for c in ws.columns}
            missing = [c for c in src.column_ids if c not in known]
            if missing:
                raise InvalidWidgetError("Some selected columns do not exist in the worksheet.")
            if ws.status != "processed":
                raise InvalidWidgetError(f"The worksheet is {ws.status}; it has no records to show.")
            return ResolvedWidget(ws, body)
        assert isinstance(src, AggregationSource)
        schema = self.ctx.loader.schema_only(ws)  # raises 409 when the worksheet has no data
        dim_type: str | None = None
        n: int | None = None
        if src.dimension is not None:
            col = column_of(ws, src.dimension)
            if col is None:
                raise InvalidWidgetError("The dimension must be a column of the source worksheet.")
            dim_type = col.inferred_type
            n = col.profile.distinct_count if col.profile else None
            if dim_type in DATE_TYPES and src.date_grain is None:
                raise InvalidWidgetError(f"'{col.display_name}' is a date: choose a date grouping (year, month, ...).")
            if dim_type not in DATE_TYPES and src.date_grain is not None:
                raise InvalidWidgetError("A date grouping can only be used with a date dimension.")
            if dim_type in DATE_TYPES:
                n = None  # categories are periods, not distinct raw dates
        for spec in src.measures:
            req = AggregateRequest(
                field=spec.field, aggregation=spec.aggregation, filters=src.filters,
                group_by=GroupBy(field=src.dimension, date_grain=src.date_grain) if src.dimension else None,
            )
            try:
                validate_aggregate(schema, req)
            except (CalculationError, AppError) as exc:
                raise InvalidWidgetError(exc.message) from exc
        if src.drill_path:
            if body.visualization_type not in DRILL_VISUALIZATIONS:
                raise InvalidWidgetError("Drill-down is available for bar, pie, donut and summary-table widgets.")
            for ref in [src.dimension, *src.drill_path]:
                dcol = column_of(ws, ref) if ref else None
                if dcol is None:
                    raise InvalidWidgetError("Every drill level must be a column of the source worksheet.")
                if dcol.inferred_type not in CATEGORICAL_TYPES:
                    raise InvalidWidgetError(
                        f"'{dcol.display_name}' is a {dcol.inferred_type} field and cannot be a drill level."
                    )
        if body.visualization_type in ("line", "area") and (src.sort_by != "key" or src.sort_dir != "asc"):
            raise InvalidWidgetError("Time-series charts must be ordered chronologically (sort by key, ascending).")
        ctx = RecContext(
            purpose=self.purpose_for(body), dimension_name=None, dimension_type=dim_type, category_count=n,
            measures=[
                MeasureInfo(measure_label(self.ctx, ws, m), measure_is_numeric(ws, m), normalize(m.aggregation))
                for m in src.measures
            ],
        )
        if src.dimension is not None:
            col = column_of(ws, src.dimension)
            ctx.dimension_name = col.display_name if col else None
        if body.visualization_type != "table":
            option = next(o for o in recommend(ctx).options if o.visualization == body.visualization_type)
            if not option.valid:
                raise InvalidWidgetError(option.reason)
        elif dim_type is not None and dim_type not in CATEGORICAL_TYPES and dim_type not in DATE_TYPES:
            raise InvalidWidgetError(f"A summary table cannot group by a '{dim_type}' field.")
        return ResolvedWidget(ws, body)
