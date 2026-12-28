"""Distinct values / ranges for filter controls, bounded and computed by the Phase 3 engine.

Never loads an unbounded category list into the browser: at most `limit` values (<= 200) are returned
with the true distinct count and a truncation flag; a search term narrows the list server-side.
"""

from app.core.exceptions import NotFoundError
from app.modules.bi_engine.calculators.aggregation import run_aggregation
from app.modules.bi_engine.schemas.common import FieldRef, FilterCondition, FilterGroup
from app.modules.bi_engine.schemas.requests import AggregateRequest, GroupBy
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.types import DATE_TYPES, NUMERIC_TYPES, kind_of
from app.modules.dashboard_engine.filters import IncompatibleFilterError
from app.modules.dashboard_engine.schemas.builder import (
    FilterOption,
    FilterOptions,
    FilterOptionsRequest,
)


class FilterOptionsService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def options(self, req: FilterOptionsRequest) -> FilterOptions:
        try:
            ws = self.ctx.worksheet(req.worksheet_id)
        except NotFoundError as exc:
            raise IncompatibleFilterError("The worksheet does not exist.") from exc
        col_meta = next((c for c in ws.columns if str(c.id) == req.column_id), None)
        if col_meta is None:
            raise IncompatibleFilterError("The field is not a column of that worksheet.")
        ds = self.ctx.loader.load(ws)
        ref = FieldRef(kind="column", id=req.column_id)
        ctype = col_meta.inferred_type
        kind = kind_of(ctype)
        if kind is None:
            raise IncompatibleFilterError(f"'{col_meta.display_name}' is a {ctype} field and cannot be filtered.")
        if ctype in DATE_TYPES or (req.mode == "range" and ctype in NUMERIC_TYPES):
            if ctype not in DATE_TYPES and ctype not in NUMERIC_TYPES:
                raise IncompatibleFilterError("A range is only available for numeric and date fields.")
            lo = run_aggregation(ds, AggregateRequest(field=ref, aggregation="min"))
            hi = run_aggregation(ds, AggregateRequest(field=ref, aggregation="max"))
            return FilterOptions(
                kind="date_range" if ctype in DATE_TYPES else "numeric_range", column_name=col_meta.display_name,
                min=lo.value, max=hi.value,
                message=None if lo.value is not None else "The field has no values to build a range from.",
            )
        filters = None
        if req.q and kind == "text":
            filters = FilterGroup(logic="and", conditions=[
                FilterCondition(field=ref, operator="contains", value=req.q.strip())
            ])
        res = run_aggregation(ds, AggregateRequest(
            field=None, aggregation="count", filters=filters,
            group_by=GroupBy(field=ref, limit=req.limit, sort_by="key", sort_dir="asc"),
        ))
        rows = res.groups or []
        return FilterOptions(
            kind="categories", column_name=col_meta.display_name,
            options=[
                FilterOption(value=None if g.is_empty else g.key, label="(empty)" if g.is_empty else str(g.key),
                             count=g.records)
                for g in rows
            ],
            total_distinct=res.total_groups if res.total_groups is not None else len(rows),
            truncated=res.groups_truncated,
        )
