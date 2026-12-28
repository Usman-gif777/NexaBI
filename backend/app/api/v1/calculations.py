import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import BIContextDep
from app.core.exceptions import AppError
from app.modules.bi_engine.schemas.entities import (
    CatalogField,
    FieldCatalog,
    KPIList,
    KPIRead,
    KPITemplate,
    MeasureList,
    MeasureRead,
    RoleUpdate,
)
from app.modules.bi_engine.schemas.requests import (
    AggregateRequest,
    DateGroupRequest,
    ExpressionRequest,
    KPIBody,
    KPIPreviewRequest,
    MeasureBody,
    PeriodComparisonRequest,
)
from app.modules.bi_engine.schemas.results import (
    AggregationResult,
    DateGroupResult,
    KPIResult,
    MeasurePreview,
    MeasureValidation,
    PeriodComparisonResult,
)
from app.modules.bi_engine.services.calculation_service import CalculationService
from app.modules.bi_engine.services.catalog_service import CatalogService
from app.modules.bi_engine.services.kpi_service import KPIService
from app.modules.bi_engine.services.measure_service import MeasureService

router = APIRouter(tags=["calculations"])
MAX_PAGE_SIZE = 100


class PaginationError(AppError):
    status_code = 422
    code = "invalid_pagination"


def _page(page: int, size: int) -> None:
    if page < 1:
        raise PaginationError("page must be 1 or greater.")
    if size < 1 or size > MAX_PAGE_SIZE:
        raise PaginationError(f"page_size must be between 1 and {MAX_PAGE_SIZE}.")


Page = Annotated[int, Query()]


@router.get("/worksheets/{worksheet_id}/fields", response_model=FieldCatalog)
def field_catalog(worksheet_id: uuid.UUID, ctx: BIContextDep) -> FieldCatalog:
    return CatalogService(ctx).catalog(ctx.worksheet(worksheet_id))


@router.patch("/worksheets/{worksheet_id}/fields/{column_id}/role", response_model=CatalogField)
def set_role(worksheet_id: uuid.UUID, column_id: uuid.UUID, body: RoleUpdate, ctx: BIContextDep) -> CatalogField:
    return CatalogService(ctx).set_role(ctx.worksheet(worksheet_id), column_id, body.role)


# measures ---------------------------------------------------------------------------------
@router.get("/worksheets/{worksheet_id}/measures", response_model=MeasureList)
def list_measures(worksheet_id: uuid.UUID, ctx: BIContextDep, page: Page = 1, page_size: Page = 50) -> MeasureList:
    _page(page, page_size)
    return MeasureService(ctx).list_page(ctx.worksheet(worksheet_id), page, page_size)


@router.post("/worksheets/{worksheet_id}/measures", response_model=MeasureRead, status_code=201)
def create_measure(worksheet_id: uuid.UUID, body: MeasureBody, ctx: BIContextDep) -> MeasureRead:
    return MeasureService(ctx).create(ctx.worksheet(worksheet_id), body)


@router.post("/worksheets/{worksheet_id}/measures/validate", response_model=MeasureValidation)
def validate_measure(worksheet_id: uuid.UUID, body: ExpressionRequest, ctx: BIContextDep) -> MeasureValidation:
    return MeasureService(ctx).validate_expression(
        ctx.worksheet(worksheet_id), body.expression, exclude_id=body.exclude_measure_id, name=body.name)


@router.post("/worksheets/{worksheet_id}/measures/preview", response_model=MeasurePreview)
def preview_measure(worksheet_id: uuid.UUID, body: ExpressionRequest, ctx: BIContextDep) -> MeasurePreview:
    return MeasureService(ctx).preview(
        ctx.worksheet(worksheet_id), body.expression, exclude_id=body.exclude_measure_id, name=body.name)


@router.get("/measures/{measure_id}", response_model=MeasureRead)
def get_measure(measure_id: uuid.UUID, ctx: BIContextDep) -> MeasureRead:
    return MeasureService(ctx).read(measure_id)


@router.put("/measures/{measure_id}", response_model=MeasureRead)
def update_measure(measure_id: uuid.UUID, body: MeasureBody, ctx: BIContextDep) -> MeasureRead:
    return MeasureService(ctx).update(measure_id, body)


@router.delete("/measures/{measure_id}", status_code=204)
def delete_measure(measure_id: uuid.UUID, ctx: BIContextDep) -> Response:
    MeasureService(ctx).delete(measure_id)
    return Response(status_code=204)


@router.post("/measures/{measure_id}/preview", response_model=MeasurePreview)
def preview_saved_measure(measure_id: uuid.UUID, ctx: BIContextDep) -> MeasurePreview:
    svc = MeasureService(ctx)
    ws, m = svc.get(measure_id)
    return svc.preview(ws, m.expression, exclude_id=str(m.id), name=None)


# aggregation / dates ----------------------------------------------------------------------
@router.post("/worksheets/{worksheet_id}/aggregate", response_model=AggregationResult)
def aggregate(worksheet_id: uuid.UUID, body: AggregateRequest, ctx: BIContextDep) -> AggregationResult:
    return CalculationService(ctx).aggregate(ctx.worksheet(worksheet_id), body)


@router.post("/worksheets/{worksheet_id}/date-groups", response_model=DateGroupResult)
def date_groups(worksheet_id: uuid.UUID, body: DateGroupRequest, ctx: BIContextDep) -> DateGroupResult:
    return CalculationService(ctx).date_groups(ctx.worksheet(worksheet_id), body)


@router.post("/worksheets/{worksheet_id}/period-comparison", response_model=PeriodComparisonResult)
def period_comparison(
    worksheet_id: uuid.UUID, body: PeriodComparisonRequest, ctx: BIContextDep
) -> PeriodComparisonResult:
    return CalculationService(ctx).compare(ctx.worksheet(worksheet_id), body)


# KPIs -------------------------------------------------------------------------------------
@router.get("/kpi-templates", response_model=list[KPITemplate])
def kpi_templates(ctx: BIContextDep) -> list[KPITemplate]:
    return KPIService(ctx).templates()


@router.get("/worksheets/{worksheet_id}/kpis", response_model=KPIList)
def list_kpis(worksheet_id: uuid.UUID, ctx: BIContextDep, page: Page = 1, page_size: Page = 50) -> KPIList:
    _page(page, page_size)
    return KPIService(ctx).list_page(ctx.worksheet(worksheet_id), page, page_size)


@router.post("/worksheets/{worksheet_id}/kpis", response_model=KPIRead, status_code=201)
def create_kpi(worksheet_id: uuid.UUID, body: KPIBody, ctx: BIContextDep) -> KPIRead:
    return KPIService(ctx).create(ctx.worksheet(worksheet_id), body)


@router.post("/worksheets/{worksheet_id}/kpis/preview", response_model=KPIResult)
def preview_kpi(worksheet_id: uuid.UUID, body: KPIPreviewRequest, ctx: BIContextDep) -> KPIResult:
    return KPIService(ctx).preview(ctx.worksheet(worksheet_id), body)


@router.get("/kpis/{kpi_id}", response_model=KPIRead)
def get_kpi(kpi_id: uuid.UUID, ctx: BIContextDep) -> KPIRead:
    return KPIService(ctx).read(kpi_id)


@router.put("/kpis/{kpi_id}", response_model=KPIRead)
def update_kpi(kpi_id: uuid.UUID, body: KPIBody, ctx: BIContextDep) -> KPIRead:
    return KPIService(ctx).update(kpi_id, body)


@router.delete("/kpis/{kpi_id}", status_code=204)
def delete_kpi(kpi_id: uuid.UUID, ctx: BIContextDep) -> Response:
    KPIService(ctx).delete(kpi_id)
    return Response(status_code=204)


@router.post("/kpis/{kpi_id}/calculate", response_model=KPIResult)
def calculate_kpi(kpi_id: uuid.UUID, ctx: BIContextDep) -> KPIResult:
    return KPIService(ctx).calculate(kpi_id)
