"""Maps an untrusted analytical intent onto NexaBI's own engine, and runs it.

The model only chooses WHAT to ask (closed intent names + aliases the server offered). Every alias is mapped back
to a real id and checked (worksheet in context, column in that worksheet, aggregation and operator allowed for the
column type); nothing is substituted when a check fails. Numbers come only from `CalculationService` and
`KPIService`. The result carries the counts of excluded (empty) records so missing values are never read as zero.
"""

from typing import Any

from app.ai.analytics_schemas import (
    AnswerComparison,
    AnswerRow,
    ResolvedFilter,
    ResolvedIntent,
    ResolvedMeasure,
    VerifiedAnswer,
)
from app.ai.analytics_spec import AnalyticalIntent
from app.ai.workbook_context import ColumnEntry, WorkbookContext
from app.core.exceptions import AppError
from app.modules.bi_engine.aggregations import normalize
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.filters import operators_for
from app.modules.bi_engine.schemas.common import (
    AggSpec,
    FieldRef,
    FilterCondition,
    FilterGroup,
)
from app.modules.bi_engine.schemas.requests import (
    AggregateRequest,
    DateGroupRequest,
    GroupBy,
    PeriodComparisonRequest,
)
from app.modules.bi_engine.schemas.results import (
    AggregationResult,
    DateGroupResult,
    KPIResult,
    PeriodComparisonResult,
)
from app.modules.bi_engine.services.calculation_service import CalculationService
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.services.kpi_service import KPIService
from app.modules.bi_engine.types import kind_of

MAX_ROWS = 25  # bounded result summary
RANK_DEFAULT = 5
NO_VALUE_OPS = {"is_empty", "is_not_empty", "is_true", "is_false"}


def up(text: str) -> str:
    """Upper-case the first letter only (str.capitalize would lower-case column names)."""
    return text[:1].upper() + text[1:]


class IntentReject(Exception):
    """A proposed intent that cannot be run as asked. `code` is stable; `message` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


class AnalyticsRunner:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx
        self.calc = CalculationService(ctx)
        self.kpis = KPIService(ctx)

    # ------------------------------------------------------------------ resolve ---------
    def resolve(self, wc: WorkbookContext, intent: AnalyticalIntent) -> ResolvedIntent:
        if intent.intent in ("unsupported", "clarification"):
            raise IntentReject(intent.intent, intent.unsupported_reason or "")
        ws_ref = intent.worksheet
        if ws_ref is None and len(wc.worksheets) == 1:
            ws_ref = next(iter(wc.worksheets))
        if ws_ref is None:
            raise IntentReject("missing_worksheet", "Which worksheet should I use for this question?")
        if ws_ref not in wc.worksheets:
            raise IntentReject("unknown_worksheet", "That worksheet is not available in the current selection.")
        ws_id = wc.worksheets[ws_ref]

        def column(ref: str | None, what: str) -> ColumnEntry:
            if not ref:
                raise IntentReject("missing_field", f"The question needs a {what} column, but none was chosen.")
            entry = wc.columns.get(ref)
            if entry is None:
                raise IntentReject("unknown_column", f"The {what} column is not part of the data I was given.")
            if entry.worksheet_ref != ws_ref:
                raise IntentReject("column_wrong_worksheet", f"The {what} column belongs to a different worksheet.")
            return entry

        if intent.intent == "kpi_explanation":
            kpi = wc.kpis.get(intent.kpi or "")
            if kpi is None or kpi.worksheet_ref != ws_ref:
                raise IntentReject("unknown_kpi", "That saved KPI was not found for this worksheet.")
            return ResolvedIntent(intent="kpi_explanation", worksheet_id=ws_id, kpi_id=kpi.kpi_id)

        filters: list[ResolvedFilter] = []
        for f in intent.filters:
            col = column(f.field, "filter")
            ops = operators_for(col.data_type)
            if f.operator not in ops:
                raise IntentReject(
                    "unsupported_operator",
                    f"'{f.operator.replace('_', ' ')}' cannot be used on '{col.name}' ({col.data_type}).",
                )
            if f.operator not in NO_VALUE_OPS and f.value is None:
                raise IntentReject("filter_needs_value", f"The filter on '{col.name}' needs a value.")
            if f.operator == "between" and f.value_to is None:
                raise IntentReject("filter_needs_value", f"The range filter on '{col.name}' needs two values.")
            filters.append(ResolvedFilter(field_id=col.column_id, operator=f.operator, value=f.value, value_to=f.value_to))

        def measure(allow_none_field: bool = True) -> ResolvedMeasure:
            if intent.measure is None:
                raise IntentReject("missing_measure", "Which measure and calculation should I use?")
            try:
                op = normalize(intent.measure.aggregation)
            except CalculationError as exc:
                raise IntentReject("unsupported_aggregation", exc.message) from exc
            if intent.measure.field is None:
                if op != "count" or not allow_none_field:
                    raise IntentReject("missing_field", "That calculation needs a column.")
                return ResolvedMeasure(field_id=None, aggregation=op)
            col = column(intent.measure.field, "measure")
            offered = set()
            for a in col.aggregations:
                try:
                    offered.add(normalize(a))
                except CalculationError:
                    continue
            if op not in offered:
                raise IntentReject(
                    "unsupported_aggregation", f"'{op}' cannot be calculated on '{col.name}' ({col.data_type})."
                )
            return ResolvedMeasure(field_id=col.column_id, aggregation=op)

        kind = intent.intent
        base: dict[str, Any] = {"worksheet_id": ws_id, "filters": filters}
        if kind == "single_metric":
            return ResolvedIntent(intent=kind, measure=measure(), **base)
        if kind in ("grouped", "ranking", "distribution"):
            dim = column(intent.dimension, "grouping")
            if kind_of(dim.data_type) == "date":
                raise IntentReject("date_dimension", f"'{dim.name}' is a date; ask for a trend over time instead.")
            m = ResolvedMeasure(field_id=None, aggregation="count") if kind == "distribution" else measure()
            sort_dir = intent.sort_dir or ("desc" if kind == "ranking" else None)
            limit = min(intent.limit or RANK_DEFAULT, 100) if kind == "ranking" else None
            return ResolvedIntent(
                intent=kind, measure=m, dimension_id=dim.column_id, sort_dir=sort_dir, limit=limit, **base
            )
        if kind in ("time_series", "comparison"):
            date = column(intent.date_field, "date")
            if kind_of(date.data_type) != "date":
                raise IntentReject("not_a_date", f"'{date.name}' is not a date column.")
            return ResolvedIntent(
                intent=kind, measure=measure(), date_field_id=date.column_id, date_grain=intent.date_grain or "month",
                comparison=intent.comparison or "previous_period" if kind == "comparison" else None,
                period=intent.period if kind == "comparison" else None, **base,
            )
        raise IntentReject("unsupported_intent", "That kind of question is not supported.")

    # ------------------------------------------------------------------ run -------------
    def _filter_group(self, r: ResolvedIntent) -> FilterGroup | None:
        if not r.filters:
            return None
        return FilterGroup(
            logic="and",
            conditions=[
                FilterCondition(field=FieldRef(id=f.field_id), operator=f.operator, value=f.value, value_to=f.value_to)  # type: ignore[arg-type]
                for f in r.filters
            ],
        )

    def _col_name(self, ws: Any, column_id: str | None) -> str | None:
        if column_id is None:
            return None
        col = next((c for c in ws.columns if str(c.id) == column_id), None)
        return col.display_name if col else None

    def run(self, r: ResolvedIntent) -> VerifiedAnswer:
        """Runs the intent. Engine errors (bad filter value, unknown field ...) surface as `IntentReject`."""
        ws = self.ctx.worksheet(r.worksheet_id)
        try:
            if r.intent == "kpi_explanation":
                assert r.kpi_id is not None
                return self._kpi(ws.name, self.kpis.calculate(r.kpi_id))
            assert r.measure is not None
            spec = AggSpec(
                field=FieldRef(id=r.measure.field_id) if r.measure.field_id else None, aggregation=r.measure.aggregation  # type: ignore[arg-type]
            )
            fg = self._filter_group(r)
            if r.intent == "time_series":
                req = DateGroupRequest(date_field=FieldRef(id=r.date_field_id or ""), grain=r.date_grain, value=spec, filters=fg)  # type: ignore[arg-type]
                return self._series(ws, r, self.calc.date_groups(ws, req))
            if r.intent == "comparison":
                creq = PeriodComparisonRequest(
                    date_field=FieldRef(id=r.date_field_id or ""), grain=r.date_grain, comparison=r.comparison or "previous_period",  # type: ignore[arg-type]
                    period=r.period, value=spec, filters=fg,
                )
                return self._compare(ws, r, self.calc.compare(ws, creq))
            group = None
            if r.dimension_id:
                group = GroupBy(
                    field=FieldRef(id=r.dimension_id), limit=r.limit or MAX_ROWS,
                    sort_by="value" if r.sort_dir else "key", sort_dir=r.sort_dir or "asc",
                )
            areq = AggregateRequest(field=spec.field, aggregation=spec.aggregation, filters=fg, group_by=group)
            return self._aggregate(ws, r, self.calc.aggregate(ws, areq))
        except IntentReject:
            raise
        except (CalculationError, AppError) as exc:
            raise IntentReject("engine_rejected", getattr(exc, "message", str(exc))) from exc

    # ------------------------------------------------------------------ builders --------
    def _filter_lines(self, ws: Any, r: ResolvedIntent) -> list[str]:
        out = []
        for f in r.filters:
            name = self._col_name(ws, f.field_id) or "column"
            op = f.operator.replace("_", " ")
            val = "" if f.value is None else f" {f.value}"
            if f.operator == "between":
                val += f" and {f.value_to}"
            out.append(f"{name} {op}{val}")
        return out

    def _metric(self, ws: Any, r: ResolvedIntent) -> str:
        assert r.measure is not None
        name = self._col_name(ws, r.measure.field_id)
        return f"{r.measure.aggregation.replace('_', ' ')} of {name}" if name else "record count"

    def _common(self, ws: Any, r: ResolvedIntent, counts: Any, warnings: list[Any], formula: str, status: str) -> dict[str, Any]:
        dim = self._col_name(ws, r.dimension_id)
        filters = self._filter_lines(ws, r)
        definition = f"{up(self._metric(ws, r))} in worksheet '{ws.name}'"
        if dim:
            definition += f", grouped by {dim}"
        if r.date_field_id:
            definition += f", by {r.date_grain} using {self._col_name(ws, r.date_field_id)}"
        if filters:
            definition += "; filters: " + "; ".join(filters)
        excluded = counts.records_excluded
        return {
            "intent": r.intent, "metric": self._metric(ws, r), "aggregation": r.measure.aggregation if r.measure else None,
            "worksheet": ws.name, "dimension": dim, "filters": filters, "definition": definition, "status": status,
            "records_total": counts.total_records, "records_in_scope": counts.records_in_scope,
            "records_with_value": counts.records_with_value, "records_excluded": excluded,
            "missing_note": (
                f"{excluded} record(s) in scope have no value for this field and are excluded, not counted as zero."
                if excluded and r.measure and r.measure.field_id else None
            ),
            "warnings": [w.message for w in warnings], "formula": formula,
        }

    def _aggregate(self, ws: Any, r: ResolvedIntent, res: AggregationResult) -> VerifiedAnswer:
        rows = [
            AnswerRow(label=g.key, is_empty=g.is_empty, value=g.value, display=g.display, records=g.records)
            for g in (res.groups or [])[:MAX_ROWS]
        ]
        return VerifiedAnswer(
            **self._common(ws, r, res.counts, res.warnings, res.trace.formula, res.status),
            value=res.value, display=res.display, rows=rows, total_groups=res.total_groups,
            groups_truncated=res.groups_truncated or bool(res.total_groups and res.total_groups > len(rows)),
        )

    def _series(self, ws: Any, r: ResolvedIntent, res: DateGroupResult) -> VerifiedAnswer:
        rows = [AnswerRow(label=x.label, value=x.value, display=x.display, records=x.records) for x in res.rows[:MAX_ROWS]]
        warnings = list(res.warnings)
        out = self._common(ws, r, res.counts, warnings, res.trace.formula, res.status)
        if res.missing_dates:
            out["warnings"].append(f"{res.missing_dates} record(s) have no date and are not in any period.")
        return VerifiedAnswer(
            **out, rows=rows, total_groups=res.total_groups,
            groups_truncated=res.groups_truncated or res.total_groups > len(rows),
            period=f"{res.first_date} to {res.last_date}" if res.first_date else None,
        )

    def _compare(self, ws: Any, r: ResolvedIntent, res: PeriodComparisonResult) -> VerifiedAnswer:
        out = self._common(ws, r, res.counts, list(res.warnings), res.trace.formula, res.status)
        if res.message:
            out["warnings"].append(res.message)
        return VerifiedAnswer(
            **out, value=res.current.value, display=res.current.display, period=res.current.label,
            comparison=AnswerComparison(
                current_label=res.current.label, current_display=res.current.display,
                previous_label=res.previous.label, previous_display=res.previous.display,
                difference_display=res.difference_display, percentage_change_display=res.percentage_change_display,
                period_source=res.period_source,
            ),
        )

    def _kpi(self, ws_name: str, res: KPIResult) -> VerifiedAnswer:
        c = res.counts
        return VerifiedAnswer(
            intent="kpi_explanation", metric=res.name or "KPI", aggregation=res.calculation_type, worksheet=ws_name,
            filters=[res.filters.description] if res.filters.description else [],
            definition=f"Saved KPI '{res.name}': {res.formula}", status=res.status, value=res.value, display=res.display,
            records_total=c.total_records, records_in_scope=c.records_in_scope, records_with_value=c.records_with_value,
            records_excluded=c.records_excluded,
            warnings=[w.message for w in res.warnings] + ([res.message] if res.message else []), formula=res.formula,
        )


