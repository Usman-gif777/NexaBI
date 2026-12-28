"""Dashboard Query Service: obtains widget data from the Phase 3 calculation engine.

No metric is calculated here. Every number comes from `run_aggregation` / `calculate_kpi` (the same
functions behind the Phase 3 APIs) or from the Phase 2 record preview. This layer only selects the
definition, merges a dashboard filter into it, aligns the engine's group rows into chart/table
payloads and carries warnings and traceability through. One dataset is loaded per worksheet per
request and shared by all widgets that read it.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import TypeAdapter, ValidationError

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.dashboard import DashboardWidget
from app.models.worksheet import Worksheet
from app.modules.bi_engine.calculators.aggregation import run_aggregation
from app.modules.bi_engine.calculators.kpi import calculate_kpi
from app.modules.bi_engine.dataset import Dataset
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.schemas.common import (
    Counts,
    FieldRef,
    FilterCondition,
    FilterGroup,
    WarningItem,
)
from app.modules.bi_engine.schemas.requests import AggregateRequest, GroupBy, KPIConfig
from app.modules.bi_engine.schemas.results import AggregationResult, GroupRow
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.types import DATE_TYPES
from app.modules.bi_engine.validators.definitions import (
    validate_aggregate,
    validate_kpi,
)
from app.modules.dashboard_engine.filters import (
    apply_number_format,
    describe_selection,
    is_active,
    merge_conditions,
    selection_condition,
)
from app.modules.dashboard_engine.schemas.api import (
    AppliedDashboardFilter,
    CalculationDetail,
    ChartPayload,
    DashboardFilter,
    KPIPayload,
    PointPayload,
    ScatterPayload,
    SeriesPayload,
    SourceInfo,
    TableColumn,
    TablePayload,
    WidgetResult,
    WidgetResultsRequest,
    WidgetStatus,
)
from app.modules.dashboard_engine.schemas.config import (
    AggregationSource,
    KPISource,
    MeasureSpec,
    RecordsSource,
    SourceDefinition,
    WidgetConfiguration,
)
from app.modules.dashboard_engine.schemas.selection import (
    AppliedFilterInfo,
    DrillInfo,
    DrillState,
    FilterSelection,
    FilterValue,
)
from app.modules.dashboard_engine.validators.widget_validator import measure_label
from app.services.worksheet_service import WorksheetService

_SOURCE = TypeAdapter(SourceDefinition)
_KPI_CONFIG: TypeAdapter[Any] = TypeAdapter(KPIConfig)
ALIGN_LIMIT = 1000  # the engine's maximum group count, used to align secondary series by key
TRUE_WORDS = {"true", "yes", "1"}


@dataclass
class WidgetSpec:
    """What the query service needs from a stored or not-yet-saved widget."""

    id: uuid.UUID
    title: str
    visualization: str
    source: SourceDefinition
    configuration: WidgetConfiguration
    worksheet_id: uuid.UUID | None
    page_id: uuid.UUID | None = None

    @classmethod
    def from_model(cls, w: DashboardWidget) -> "WidgetSpec":
        return cls(
            id=w.id,
            title=w.title,
            visualization=w.visualization_type,
            source=_SOURCE.validate_python(w.source_definition),
            configuration=WidgetConfiguration.model_validate(w.configuration),
            worksheet_id=w.source_worksheet_id,
            page_id=w.dashboard_page_id,
        )


class _Unavailable(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _now() -> datetime:
    return datetime.now(UTC)


def _is_date(ds: Dataset, ref: FieldRef) -> bool:
    return ds.field(ref).type in DATE_TYPES


def filter_condition(ds: Dataset, flt: DashboardFilter) -> FilterCondition:
    """Translate a clicked category into an exact-match Phase 3 filter condition."""
    col = ds.field(flt.field)
    if col.type in DATE_TYPES:
        raise CalculationError(
            f"'{col.name}' is a date; period selections cannot be used as a dashboard filter."
        )
    if flt.value is None:
        return FilterCondition(field=flt.field, operator="is_empty")
    if col.type == "boolean":
        return FilterCondition(
            field=flt.field, operator="is_true" if flt.value.strip().lower() in TRUE_WORDS else "is_false"
        )
    return FilterCondition(field=flt.field, operator="equals", value=flt.value, case_sensitive=True)


def merge_filters(existing: FilterGroup | None, extra: FilterCondition | None) -> FilterGroup | None:
    if extra is None:
        return existing
    if existing is None:
        return FilterGroup(logic="and", conditions=[extra])
    return FilterGroup(logic="and", conditions=[existing, extra])


def _legacy_selection(flt: DashboardFilter) -> FilterSelection:
    return FilterSelection(
        origin="cross", worksheet_id=flt.worksheet_id, field=flt.field, kind="values",
        value=FilterValue(values=[flt.value]), source_widget_id=flt.source_widget_id,
    )


def _describe_safe(ds: Dataset | None, sel: FilterSelection) -> str:
    if ds is None:
        return "Filter"
    try:
        return describe_selection(ds, sel)
    except (CalculationError, AppError):
        return "Filter"


def _dec(v: str | None) -> Decimal | None:
    try:
        return Decimal(v) if v is not None else None
    except InvalidOperation:
        return None


def _period_gaps(categories: list[str | None], grain: str | None) -> str | None:
    """Describe missing periods between the first and last plotted period (never filled in)."""
    keys = [c for c in categories if c is not None]
    if len(keys) < 2 or grain not in ("year_month", "year"):
        return None
    try:
        if grain == "year":
            nums = sorted(int(k) for k in keys)
            missing = (nums[-1] - nums[0] + 1) - len(set(nums))
        else:
            idx = sorted(int(k[:4]) * 12 + int(k[5:7]) - 1 for k in keys)
            missing = (idx[-1] - idx[0] + 1) - len(set(idx))
    except (ValueError, IndexError):
        return None
    if missing <= 0:
        return None
    unit = "year" if grain == "year" else "month"
    return (
        f"{missing} {unit}{'s' if missing != 1 else ''} between {keys[0]} and {keys[-1]} "
        "have no records and are not plotted; no values were invented for them."
    )


class DashboardQueryService:
    def __init__(
        self, ctx: BIContext, worksheet_service: WorksheetService, project_id: uuid.UUID | None = None
    ) -> None:
        self.ctx = ctx
        self.worksheet_service = worksheet_service
        self.project_id = project_id  # when set, only this project's worksheets are readable
        self._ws: dict[uuid.UUID, Worksheet | _Unavailable] = {}
        self._ds: dict[uuid.UUID, Dataset | _Unavailable | AppError] = {}
        self._kpis: dict[uuid.UUID, Any] = {}

    # ------------------------------------------------------------------ sources -----------
    def _worksheet(self, worksheet_id: uuid.UUID | None) -> Worksheet:
        if worksheet_id is None:
            raise _Unavailable("The source worksheet no longer exists.")
        cached = self._ws.get(worksheet_id)
        if cached is None:
            try:
                cached = self.ctx.worksheet(worksheet_id)
            except NotFoundError:
                cached = _Unavailable("The source worksheet no longer exists.")
            self._ws[worksheet_id] = cached
        if isinstance(cached, _Unavailable):
            raise cached
        if self.project_id is not None and cached.data_source.project_id != self.project_id:
            raise _Unavailable("The source worksheet does not belong to this dashboard's project.")
        if cached.status != "processed":
            raise _Unavailable(f"The source worksheet is {cached.status} and has no data to calculate on.")
        return cached

    def _dataset(self, worksheet_id: uuid.UUID | None) -> Dataset:
        ws = self._worksheet(worksheet_id)
        assert worksheet_id is not None
        cached = self._ds.get(worksheet_id)
        if cached is None:
            try:
                cached = self.ctx.loader.load(ws)
            except (ConflictError, NotFoundError) as exc:
                cached = _Unavailable(exc.message)
            except AppError as exc:
                cached = exc
            self._ds[worksheet_id] = cached
        if isinstance(cached, _Unavailable):
            raise cached
        if isinstance(cached, AppError):
            raise cached
        return cached

    def _source_info(self, worksheet_id: uuid.UUID | None, reason: str | None = None) -> SourceInfo:
        if worksheet_id is None:
            return SourceInfo(worksheet_id=None, available=False, reason=reason or "The source worksheet no longer exists.")
        cached = self._ws.get(worksheet_id)
        if cached is None:
            try:
                self._worksheet(worksheet_id)
            except _Unavailable:
                pass
            cached = self._ws.get(worksheet_id)
        if isinstance(cached, Worksheet):
            return SourceInfo(
                worksheet_id=cached.id, worksheet_name=cached.name,
                data_source_filename=cached.data_source.original_filename,
                available=reason is None and cached.status == "processed", reason=reason,
            )
        return SourceInfo(worksheet_id=worksheet_id, available=False, reason=reason or "The source worksheet no longer exists.")

    # ------------------------------------------------------------------ public ------------
    def compute(
        self, spec: WidgetSpec, flt: DashboardFilter | None = None, opts: WidgetResultsRequest | None = None
    ) -> WidgetResult:
        opts = opts or WidgetResultsRequest()
        if flt is not None:  # the Phase 4 single click-filter is just one cross-filter selection
            opts = opts.model_copy(update={"selections": [_legacy_selection(flt), *opts.selections]})
        worksheet_id = spec.worksheet_id
        try:
            if isinstance(spec.source, KPISource):
                kpi = self._kpi(spec.source.kpi_id)
                worksheet_id = kpi.worksheet_id
            ds = self._dataset(worksheet_id) if not isinstance(spec.source, RecordsSource) else None
            if isinstance(spec.source, KPISource):
                assert ds is not None
                return self._kpi_widget(spec, ds, opts)
            if isinstance(spec.source, RecordsSource):
                return self._records_widget(spec, opts)
            assert ds is not None
            return self._aggregation_widget(spec, ds, opts)
        except _Unavailable as exc:
            return self._failed(spec, "unavailable", exc.message, worksheet_id, exc.message)
        except CalculationError as exc:
            return self._failed(spec, "error", exc.message, worksheet_id)
        except AppError as exc:
            return self._failed(spec, "error", exc.message, worksheet_id)
        except ValidationError:
            return self._failed(spec, "error", "The stored widget configuration is no longer valid.", worksheet_id)

    def _kpi(self, kpi_id: uuid.UUID) -> Any:
        if kpi_id not in self._kpis:
            self._kpis[kpi_id] = self.ctx.bi.get_kpi(kpi_id)
        kpi = self._kpis[kpi_id]
        if kpi is None:
            raise _Unavailable("The saved KPI used by this widget no longer exists.")
        return kpi

    def _failed(
        self, spec: WidgetSpec, status: WidgetStatus, message: str, worksheet_id: uuid.UUID | None,
        reason: str | None = None,
    ) -> WidgetResult:
        return WidgetResult(
            widget_id=spec.id, title=spec.title, visualization_type=spec.visualization, status=status,
            message=message, source=self._source_info(worksheet_id, reason), calculated_at=_now(),
        )

    # ------------------------------------------------------------------ filters -----------
    def _applied(
        self, spec: WidgetSpec, worksheet_id: uuid.UUID | None, ds: Dataset | None, sels: list[FilterSelection]
    ) -> tuple[list[FilterCondition | FilterGroup], AppliedDashboardFilter | None, list[AppliedFilterInfo]]:
        """Which active selections apply to this widget, as Phase 3 conditions, plus an honest report."""
        conds: list[FilterCondition | FilterGroup] = []
        infos: list[AppliedFilterInfo] = []
        for sel in sels:
            if not is_active(sel):
                continue
            if sel.scope == "page" and sel.page_id != spec.page_id:
                continue  # out of scope by design, not worth reporting
            if sel.scope == "widget" and sel.widget_id != spec.id:
                continue
            origin = sel.origin
            if sel.source_widget_id == spec.id:
                infos.append(AppliedFilterInfo(
                    filter_id=sel.filter_id, origin=origin, applied=False,
                    description=_describe_safe(ds, sel),
                    reason="This is the widget the selection was made in.",
                ))
                continue
            if worksheet_id != sel.worksheet_id or ds is None:
                infos.append(AppliedFilterInfo(
                    filter_id=sel.filter_id, origin=origin, applied=False, description=_describe_safe(ds, sel),
                    reason="Not applied: this widget reads a different worksheet.",
                ))
                continue
            try:
                cond = selection_condition(ds, sel)
            except (CalculationError, AppError) as exc:
                infos.append(AppliedFilterInfo(
                    filter_id=sel.filter_id, origin=origin, applied=False, description=_describe_safe(ds, sel),
                    reason=f"Not applied: {exc.message}",
                ))
                continue
            if cond is not None:
                conds.append(cond)
                infos.append(AppliedFilterInfo(
                    filter_id=sel.filter_id, origin=origin, applied=True, description=describe_selection(ds, sel),
                ))
        if not infos:
            return conds, None, infos
        applied = [i for i in infos if i.applied]
        summary = AppliedDashboardFilter(
            applied=bool(applied),
            description="; ".join(i.description for i in applied) or None,
            reason=None if applied else infos[0].reason,
        )
        return conds, summary, infos

    # ------------------------------------------------------------------ drill -------------
    def _drill(
        self, spec: WidgetSpec, src: AggregationSource, ds: Dataset, drill: DrillState | None
    ) -> tuple[AggregationSource, DrillInfo | None, list[FilterCondition | FilterGroup]]:
        """Resolve the configured drill path for the widget's current level (never invented)."""
        if not src.drill_path or src.dimension is None:
            return src, None, []
        levels = [src.dimension, *src.drill_path]
        values = list(drill.values) if drill is not None and drill.widget_id == spec.id else []
        if len(values) > len(src.drill_path):
            raise CalculationError("This widget has no further drill level.")
        conds: list[FilterCondition | FilterGroup] = []
        for ref, val in zip(levels, values, strict=False):
            sel = FilterSelection(
                worksheet_id=spec.worksheet_id or uuid.UUID(int=0), field=ref, kind="values",
                value=FilterValue(values=[val]),
            )
            cond = selection_condition(ds, sel)
            assert cond is not None
            conds.append(cond)
        k = len(values)
        eff = src.model_copy(update={"dimension": levels[k]})
        names = [ds.field(r).name for r in levels]
        info = DrillInfo(
            levels=names, level=k, level_name=names[k], values=values, can_drill_down=k < len(src.drill_path),
            next_level=names[k + 1] if k < len(src.drill_path) else None,
        )
        return eff, info, conds

    # ------------------------------------------------------------------ KPI ---------------
    def _kpi_widget(self, spec: WidgetSpec, ds: Dataset, opts: WidgetResultsRequest) -> WidgetResult:
        assert isinstance(spec.source, KPISource)
        kpi = self._kpi(spec.source.kpi_id)
        config = _KPI_CONFIG.validate_python(kpi.configuration)
        conds, applied, infos = self._applied(spec, kpi.worksheet_id, ds, opts.selections)
        if conds:
            config = config.model_copy(update={"filters": merge_conditions(config.filters, conds)})
        validate_kpi(ds, config)
        r = calculate_kpi(ds, kpi.name, kpi.format_type, config)
        comparison = None
        if r.comparison is not None:
            comparison = r.comparison.model_dump(mode="json", exclude={"trace", "counts", "warnings"})
        return WidgetResult(
            widget_id=spec.id, title=spec.title, visualization_type="kpi", status=r.status, message=r.message,
            source=self._source_info(kpi.worksheet_id),
            kpi=KPIPayload(
                name=kpi.name, calculation_type=r.calculation_type, value=r.value,
                display=apply_number_format(r.value, r.display, spec.configuration.number_format),
                format_type=r.format_type, status=r.status, message=r.message, numerator=r.numerator,
                denominator=r.denominator, comparison=comparison,
            ),
            calculations=[CalculationDetail(
                label=kpi.name, formula=r.formula, status=r.status, counts=r.counts, warnings=r.warnings, trace=r.trace,
            )],
            warnings=_dedupe(r.warnings), dashboard_filter=applied, applied_filters=infos, calculated_at=_now(),
        )

    # ------------------------------------------------------------------ charts / tables ---
    def _run(
        self, ds: Dataset, src: AggregationSource, spec_m: MeasureSpec, conds: list[FilterCondition | FilterGroup], *,
        limit: int, sort_by: str, sort_dir: str,
    ) -> AggregationResult:
        assert src.dimension is not None
        req = AggregateRequest(
            field=spec_m.field, aggregation=spec_m.aggregation, filters=merge_conditions(src.filters, conds),
            group_by=GroupBy(
                field=src.dimension, date_grain=src.date_grain, limit=limit,
                sort_by=sort_by, sort_dir=sort_dir,  # type: ignore[arg-type]
            ),
        )
        validate_aggregate(ds, req)
        return run_aggregation(ds, req)

    def _grouped(
        self, ds: Dataset, src: AggregationSource, conds: list[FilterCondition | FilterGroup], limit: int
    ) -> tuple[list[AggregationResult], list[GroupRow], int, bool]:
        """Run every measure over the same dimension; categories come from the first measure."""
        first = self._run(ds, src, src.measures[0], conds, limit=limit, sort_by=src.sort_by, sort_dir=src.sort_dir)
        results = [first]
        for m in src.measures[1:]:
            results.append(self._run(ds, src, m, conds, limit=ALIGN_LIMIT, sort_by="key", sort_dir="asc"))
        rows = first.groups or []
        return results, rows, first.total_groups or len(rows), first.groups_truncated

    def _details(self, ws: Worksheet, src: AggregationSource, results: list[AggregationResult]) -> list[CalculationDetail]:
        return [
            CalculationDetail(
                label=measure_label(self.ctx, ws, m), formula=r.trace.formula, status=r.status,
                counts=r.counts, warnings=r.warnings, trace=r.trace,
            )
            for m, r in zip(src.measures, results, strict=True)
        ]

    @staticmethod
    def _by_key(r: AggregationResult) -> dict[tuple[bool, str | None], GroupRow]:
        return {(g.is_empty, g.key): g for g in (r.groups or [])}

    def _aggregation_widget(self, spec: WidgetSpec, ds: Dataset, opts: WidgetResultsRequest) -> WidgetResult:
        src = spec.source
        assert isinstance(src, AggregationSource) and src.dimension is not None
        ws = self._worksheet(spec.worksheet_id)
        nf = spec.configuration.number_format
        conds, applied, infos = self._applied(spec, spec.worksheet_id, ds, opts.selections)
        src, drill_info, drill_conds = self._drill(spec, src, ds, opts.drill)
        assert src.dimension is not None
        conds = [*conds, *drill_conds]
        dim = ds.field(src.dimension)
        if spec.visualization == "table":
            return self._summary_table(spec, ds, ws, src, conds, applied, infos, drill_info, opts)
        results, rows, total, truncated = self._grouped(ds, src, conds, src.limit)
        warnings = _dedupe([w for r in results for w in r.warnings])
        keys = [(g.is_empty, g.key) for g in rows]
        details = self._details(ws, src, results)
        status = _worst([r.status for r in results])
        if not rows:
            return WidgetResult(
                widget_id=spec.id, title=spec.title, visualization_type=spec.visualization, status="no_data",
                message="No records match, so there is nothing to plot.", source=self._source_info(ws.id),
                calculations=details, warnings=warnings, dashboard_filter=applied, applied_filters=infos,
                drill=drill_info, calculated_at=_now(),
            )
        filterable = dim.type not in DATE_TYPES
        if spec.visualization == "scatter":
            ax = self._by_key(results[0])
            ay = self._by_key(results[1]) if len(results) > 1 else {}
            points = []
            for k in keys:
                gx, gy = ax.get(k), ay.get(k)
                points.append(PointPayload(
                    label=k[1], x=gx.value if gx else None, y=gy.value if gy else None,
                    x_display=apply_number_format(gx.value, gx.display, nf) if gx else None,
                    y_display=apply_number_format(gy.value, gy.display, nf) if gy else None,
                ))
            scatter = ScatterPayload(
                dimension_name=dim.name, x_name=details[0].label, y_name=details[1].label if len(details) > 1 else "",
                points=points, shown_points=len(points), total_points=total, truncated=truncated, filterable=filterable,
            )
            return WidgetResult(
                widget_id=spec.id, title=spec.title, visualization_type="scatter", status=status,
                source=self._source_info(ws.id), scatter=scatter, calculations=details, warnings=warnings,
                dashboard_filter=applied, applied_filters=infos, calculated_at=_now(),
            )
        series = []
        for d, r in zip(details, results, strict=True):
            by = self._by_key(r)
            series.append(SeriesPayload(
                name=d.label, values=[by[k].value if k in by else None for k in keys],
                displays=[apply_number_format(by[k].value, by[k].display, nf) if k in by else None for k in keys],
            ))
        categories = [k[1] for k in keys]
        gap = _period_gaps(categories, src.date_grain) if spec.visualization in ("line", "area", "bar") else None
        if gap:
            warnings.append(WarningItem(code="period_gaps", message=gap))
        chart = ChartPayload(
            dimension_id=src.dimension.id, dimension_name=dim.name, dimension_type=dim.type,
            date_grain=src.date_grain, categories=categories, series=series, shown_categories=len(keys),
            total_categories=total, truncated=truncated, filterable=filterable,
        )
        return WidgetResult(
            widget_id=spec.id, title=spec.title, visualization_type=spec.visualization,
            status="warning" if (warnings and status == "ok") else status, source=self._source_info(ws.id),
            chart=chart, calculations=details, warnings=warnings, dashboard_filter=applied, applied_filters=infos,
            drill=drill_info, calculated_at=_now(),
        )

    def _summary_table(
        self, spec: WidgetSpec, ds: Dataset, ws: Worksheet, src: AggregationSource,
        conds: list[FilterCondition | FilterGroup], applied: AppliedDashboardFilter | None,
        infos: list[AppliedFilterInfo], drill_info: DrillInfo | None, opts: WidgetResultsRequest,
    ) -> WidgetResult:
        assert src.dimension is not None
        nf = spec.configuration.number_format
        results, rows, _total, truncated = self._grouped(ds, src, conds, src.limit)
        details = self._details(ws, src, results)
        dim = ds.field(src.dimension)
        by = [self._by_key(r) for r in results]
        table_rows: list[list[str | None]] = []
        raw: list[list[Decimal | None]] = []
        for g in rows:
            k = (g.is_empty, g.key)
            table_rows.append([g.key, *[
                (apply_number_format(b[k].value, b[k].display, nf) if k in b else None) for b in by
            ]])
            raw.append([_dec(b[k].value) if k in b else None for b in by])
        columns = [TableColumn(key="dim", label=dim.name), *[
            TableColumn(key=f"m{i}", label=d.label, numeric=True) for i, d in enumerate(details)
        ]]
        order = list(range(len(table_rows)))
        sort_key = opts.table_sort if opts.table_sort in {c.key for c in columns} else None
        if sort_key == "dim":
            order.sort(key=lambda i: (table_rows[i][0] is None, (table_rows[i][0] or "").casefold()),
                       reverse=opts.table_sort_dir == "desc")
        elif sort_key:
            j = int(sort_key[1:])
            present = [i for i in order if raw[i][j] is not None]
            absent = [i for i in order if raw[i][j] is None]
            present.sort(key=lambda i: raw[i][j], reverse=opts.table_sort_dir == "desc")  # type: ignore[arg-type,return-value]
            order = present + absent
        size = opts.table_page_size or spec.configuration.table_page_size
        start = (opts.table_page - 1) * size
        page_rows = [table_rows[i] for i in order[start : start + size]]
        warnings = _dedupe([w for r in results for w in r.warnings])
        status = _worst([r.status for r in results]) if rows else "no_data"
        return WidgetResult(
            widget_id=spec.id, title=spec.title, visualization_type="table", status=status,
            message=None if rows else "No records match.", source=self._source_info(ws.id),
            table=TablePayload(
                mode="summary", columns=columns, rows=page_rows, page=opts.table_page, page_size=size,
                total_rows=len(table_rows), sort=sort_key, sort_dir=opts.table_sort_dir, truncated=truncated,
            ),
            calculations=details, warnings=warnings, dashboard_filter=applied, applied_filters=infos,
            drill=drill_info, calculated_at=_now(),
        )

    def _records_widget(self, spec: WidgetSpec, opts: WidgetResultsRequest) -> WidgetResult:
        src = spec.source
        assert isinstance(src, RecordsSource)
        ws = self._worksheet(spec.worksheet_id)
        size = opts.table_page_size or spec.configuration.table_page_size
        preview = self.worksheet_service.preview(ws.id, opts.table_page, size, None)
        by_id = {str(c.id): i for i, c in enumerate(preview.columns)}
        wanted = [c for c in src.column_ids if c in by_id]
        if not wanted:
            raise _Unavailable("None of the selected columns exist in the worksheet any more.")
        names = {str(c.id): c.display_name for c in preview.columns}
        # empty cells stay empty (None), never rendered as 0
        rows = [
            [None if r.values[by_id[c]] is None else str(r.values[by_id[c]]) for c in wanted] for r in preview.rows
        ]
        warnings = _dedupe(self.ctx.loader.warnings_for(ws))
        return WidgetResult(
            widget_id=spec.id, title=spec.title, visualization_type="table",
            status="warning" if warnings else "ok", source=self._source_info(ws.id),
            table=TablePayload(
                mode="records", columns=[TableColumn(key=c, label=names[c]) for c in wanted], rows=rows,
                page=preview.page, page_size=preview.page_size, total_rows=preview.total_rows,
                truncated=preview.is_truncated,
            ),
            calculations=[CalculationDetail(
                label="Detailed records", formula="Stored worksheet rows (no calculation)", status="ok",
                warnings=warnings,
            )],
            warnings=warnings,
            dashboard_filter=AppliedDashboardFilter(
                applied=False, reason="Detailed records are shown unfiltered; filters apply to calculated widgets."
            ) if opts.selections else None,
            applied_filters=[
                AppliedFilterInfo(
                    filter_id=s.filter_id, origin=s.origin, applied=False, description="",
                    reason="Detailed records are shown unfiltered; filters apply to calculated widgets.",
                )
                for s in opts.selections if is_active(s) and s.source_widget_id != spec.id
            ],
            calculated_at=_now(),
        )


def _dedupe(items: list[WarningItem]) -> list[WarningItem]:
    seen: set[tuple[str, str]] = set()
    out: list[WarningItem] = []
    for w in items:
        key = (w.code, w.message)
        if key not in seen:
            seen.add(key)
            out.append(w)
    return out


_ORDER = {"error": 5, "undefined": 4, "no_data": 3, "warning": 2, "ok": 1}


def _worst(statuses: list[str]) -> WidgetStatus:
    return max(statuses, key=lambda s: _ORDER.get(s, 0)) if statuses else "ok"  # type: ignore[return-value]


__all__ = ["DashboardQueryService", "WidgetSpec", "filter_condition", "merge_filters"]
_ = Counts, FieldRef  # re-exported types used by callers' annotations
