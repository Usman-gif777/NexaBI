from app.models.worksheet import Worksheet
from app.modules.bi_engine.calculators.aggregation import run_aggregation
from app.modules.bi_engine.calculators.periods import compare_periods, date_groups
from app.modules.bi_engine.schemas.requests import (
    AggregateRequest,
    DateGroupRequest,
    PeriodComparisonRequest,
)
from app.modules.bi_engine.schemas.results import (
    AggregationResult,
    DateGroupResult,
    PeriodComparisonResult,
)
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.validators.definitions import validate_aggregate


class CalculationService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def aggregate(self, ws: Worksheet, req: AggregateRequest) -> AggregationResult:
        validate_aggregate(self.ctx.loader.schema_only(ws), req)
        return run_aggregation(self.ctx.loader.load(ws), req)

    def date_groups(self, ws: Worksheet, req: DateGroupRequest) -> DateGroupResult:
        return date_groups(self.ctx.loader.load(ws), req)

    def compare(self, ws: Worksheet, req: PeriodComparisonRequest) -> PeriodComparisonResult:
        return compare_periods(self.ctx.loader.load(ws), req)[0]
