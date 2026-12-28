import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel

from app.api.deps import (
    BuilderServiceDep,
    DashboardServiceDep,
    FilterOptionsServiceDep,
    GenerationServiceDep,
    RecommendationServiceDep,
    ResultsServiceDep,
)
from app.api.guard import AccessServiceDep, CurrentUser
from app.modules.dashboard_engine.schemas.api import (
    DashboardConfiguration,
    DashboardCreate,
    DashboardList,
    DashboardPlan,
    DashboardRead,
    DashboardResults,
    DashboardUpdate,
    GenerateRequest,
    PageBody,
    PageRead,
    PageReorder,
    RecommendationRequest,
    RecommendationResponse,
    ResultsRequest,
    WidgetPreviewRequest,
    WidgetRead,
    WidgetResult,
    WidgetResultsRequest,
    WidgetTrace,
)
from app.modules.dashboard_engine.schemas.builder import (
    DocumentSave,
    EvaluateRequest,
    FilterDefinitionBody,
    FilterDefinitionRead,
    FilterOptions,
    FilterOptionsRequest,
    PageLayoutUpdate,
    ValidationReport,
)
from app.modules.dashboard_engine.schemas.config import WidgetBody


class DashboardAccess(BaseModel):
    role: Literal["owner", "editor", "viewer"]
    can_edit: bool
    can_manage: bool


router = APIRouter(tags=["dashboards"])
PageQ = Annotated[int, Query(ge=1)]
PageSizeQ = Annotated[int, Query(ge=1, le=100)]


# generation / recommendations (static paths first) ----------------------------------------
@router.post("/dashboards/recommendations", response_model=RecommendationResponse)
def recommend(body: RecommendationRequest, svc: RecommendationServiceDep) -> RecommendationResponse:
    return svc.recommend(body)


@router.post("/dashboards/plan", response_model=DashboardPlan)
def plan_dashboard(body: GenerateRequest, svc: GenerationServiceDep) -> DashboardPlan:
    """Dashboard preview: the validated page/widget plan, nothing is stored."""
    return svc.plan(body)


@router.post("/dashboards/widget-preview", response_model=WidgetResult)
def preview_widget(body: WidgetPreviewRequest, svc: ResultsServiceDep) -> WidgetResult:
    return svc.preview_widget(body)


@router.post("/dashboards/evaluate", response_model=list[WidgetResult])
def evaluate_widgets(body: EvaluateRequest, svc: ResultsServiceDep) -> list[WidgetResult]:
    """Calculate unsaved widgets with runtime filters / drill (edit mode and preview). Nothing is stored."""
    return svc.evaluate(body)


@router.post("/dashboards/filter-options", response_model=FilterOptions)
def filter_options(body: FilterOptionsRequest, svc: FilterOptionsServiceDep) -> FilterOptions:
    return svc.options(body)


@router.post("/dashboards/generate", response_model=DashboardRead, status_code=201)
def generate_dashboard(body: GenerateRequest, svc: GenerationServiceDep) -> DashboardRead:
    return svc.generate(body)


# dashboards -------------------------------------------------------------------------------
@router.get("/dashboards", response_model=DashboardList)
def list_dashboards(
    svc: DashboardServiceDep,
    user: CurrentUser,
    access: AccessServiceDep,
    project_id: uuid.UUID | None = None,
    status: Literal["draft", "published"] | None = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    page: PageQ = 1,
    page_size: PageSizeQ = 20,
) -> DashboardList:
    owned = set(access.visible_project_ids(user.id))
    visible = (list(owned), list(access.repo.shared_dashboard_ids(user.id)))
    result = svc.list_page(project_id=project_id, status=status, q=q, page=page, page_size=page_size, visible=visible)
    for item in result.items:
        item.my_role = "owner" if item.project_id in owned else access.repo.share_role(user.id, item.id)  # type: ignore[assignment]
    return result


@router.get("/dashboards/{dashboard_id}/access", response_model=DashboardAccess)
def dashboard_access(dashboard_id: uuid.UUID, user: CurrentUser, access: AccessServiceDep) -> DashboardAccess:
    """The caller's role on this dashboard, so the UI shows only the controls that will work."""
    role = access.require_dashboard(user.id, dashboard_id, "viewer")
    return DashboardAccess(role=role, can_edit=role in ("owner", "editor"), can_manage=role == "owner")


@router.post("/dashboards", response_model=DashboardRead, status_code=201)
def create_dashboard(body: DashboardCreate, svc: DashboardServiceDep) -> DashboardRead:
    return svc.create(body)


@router.get("/dashboards/{dashboard_id}", response_model=DashboardRead)
def get_dashboard(dashboard_id: uuid.UUID, svc: DashboardServiceDep) -> DashboardRead:
    return svc.read(dashboard_id)


@router.put("/dashboards/{dashboard_id}", response_model=DashboardRead)
def update_dashboard(dashboard_id: uuid.UUID, body: DashboardUpdate, svc: DashboardServiceDep) -> DashboardRead:
    return svc.update(dashboard_id, body)


@router.delete("/dashboards/{dashboard_id}", status_code=204)
def delete_dashboard(dashboard_id: uuid.UUID, svc: DashboardServiceDep) -> Response:
    svc.delete(dashboard_id)
    return Response(status_code=204)


@router.get("/dashboards/{dashboard_id}/configuration", response_model=DashboardConfiguration)
def get_configuration(dashboard_id: uuid.UUID, svc: DashboardServiceDep) -> DashboardConfiguration:
    return svc.configuration(dashboard_id)


@router.post("/dashboards/{dashboard_id}/results", response_model=DashboardResults)
def dashboard_results(dashboard_id: uuid.UUID, body: ResultsRequest, svc: ResultsServiceDep) -> DashboardResults:
    return svc.results(dashboard_id, body)


@router.post("/dashboards/{dashboard_id}/refresh", response_model=DashboardResults)
def refresh_dashboard(dashboard_id: uuid.UUID, svc: ResultsServiceDep) -> DashboardResults:
    return svc.results(dashboard_id, ResultsRequest(), refresh=True)


# pages ------------------------------------------------------------------------------------
@router.get("/dashboards/{dashboard_id}/pages", response_model=list[PageRead])
def list_pages(dashboard_id: uuid.UUID, svc: DashboardServiceDep) -> list[PageRead]:
    return svc.list_pages(dashboard_id)


@router.post("/dashboards/{dashboard_id}/pages", response_model=PageRead, status_code=201)
def create_page(dashboard_id: uuid.UUID, body: PageBody, svc: DashboardServiceDep) -> PageRead:
    return svc.create_page(dashboard_id, body)


@router.put("/dashboards/{dashboard_id}/pages/order", response_model=list[PageRead])
def reorder_pages(dashboard_id: uuid.UUID, body: PageReorder, svc: DashboardServiceDep) -> list[PageRead]:
    return svc.reorder_pages(dashboard_id, body)


@router.put("/dashboard-pages/{page_id}", response_model=PageRead)
def update_page(page_id: uuid.UUID, body: PageBody, svc: DashboardServiceDep) -> PageRead:
    return svc.update_page(page_id, body)


@router.delete("/dashboard-pages/{page_id}", status_code=204)
def delete_page(page_id: uuid.UUID, svc: DashboardServiceDep) -> Response:
    svc.delete_page(page_id)
    return Response(status_code=204)


# widgets ----------------------------------------------------------------------------------
@router.get("/dashboard-pages/{page_id}/widgets", response_model=list[WidgetRead])
def list_widgets(page_id: uuid.UUID, svc: DashboardServiceDep) -> list[WidgetRead]:
    return svc.list_widgets(page_id)


@router.post("/dashboard-pages/{page_id}/widgets", response_model=WidgetRead, status_code=201)
def create_widget(page_id: uuid.UUID, body: WidgetBody, svc: DashboardServiceDep) -> WidgetRead:
    return svc.create_widget(page_id, body)


@router.get("/dashboard-widgets/{widget_id}", response_model=WidgetRead)
def get_widget(widget_id: uuid.UUID, svc: DashboardServiceDep) -> WidgetRead:
    return svc.read_widget(widget_id)


@router.put("/dashboard-widgets/{widget_id}", response_model=WidgetRead)
def update_widget(widget_id: uuid.UUID, body: WidgetBody, svc: DashboardServiceDep) -> WidgetRead:
    return svc.update_widget(widget_id, body)


@router.delete("/dashboard-widgets/{widget_id}", status_code=204)
def delete_widget(widget_id: uuid.UUID, svc: DashboardServiceDep) -> Response:
    svc.delete_widget(widget_id)
    return Response(status_code=204)


@router.post("/dashboard-widgets/{widget_id}/results", response_model=WidgetResult)
def widget_results(widget_id: uuid.UUID, body: WidgetResultsRequest, svc: ResultsServiceDep) -> WidgetResult:
    return svc.widget_results(widget_id, body)


@router.post("/dashboard-widgets/{widget_id}/refresh", response_model=WidgetResult)
def refresh_widget(widget_id: uuid.UUID, body: WidgetResultsRequest, svc: ResultsServiceDep) -> WidgetResult:
    return svc.widget_results(widget_id, body)


@router.get("/dashboard-widgets/{widget_id}/trace", response_model=WidgetTrace)
def widget_trace(widget_id: uuid.UUID, svc: ResultsServiceDep) -> WidgetTrace:
    return svc.widget_trace(widget_id)


# builder: document save, layout, filters, validation, publishing --------------------------
@router.put("/dashboards/{dashboard_id}/document", response_model=DashboardRead)
def save_document(dashboard_id: uuid.UUID, body: DocumentSave, svc: BuilderServiceDep) -> DashboardRead:
    """Atomically save the whole editable configuration (409 `version_conflict` when stale)."""
    return svc.save_document(dashboard_id, body)


@router.post("/dashboards/{dashboard_id}/validate", response_model=ValidationReport)
def validate_dashboard(dashboard_id: uuid.UUID, svc: BuilderServiceDep) -> ValidationReport:
    return svc.validate(dashboard_id)


@router.post("/dashboards/{dashboard_id}/publish", response_model=DashboardRead)
def publish_dashboard(dashboard_id: uuid.UUID, svc: BuilderServiceDep) -> DashboardRead:
    return svc.publish(dashboard_id)


@router.post("/dashboards/{dashboard_id}/unpublish", response_model=DashboardRead)
def unpublish_dashboard(dashboard_id: uuid.UUID, svc: BuilderServiceDep) -> DashboardRead:
    return svc.unpublish(dashboard_id)


@router.get("/dashboards/{dashboard_id}/filters", response_model=list[FilterDefinitionRead])
def list_filters(dashboard_id: uuid.UUID, svc: BuilderServiceDep) -> list[FilterDefinitionRead]:
    return svc.list_filters(dashboard_id)


@router.post("/dashboards/{dashboard_id}/filters", response_model=FilterDefinitionRead, status_code=201)
def create_filter(dashboard_id: uuid.UUID, body: FilterDefinitionBody, svc: BuilderServiceDep) -> FilterDefinitionRead:
    return svc.create_filter(dashboard_id, body)


@router.put("/dashboard-filters/{filter_id}", response_model=FilterDefinitionRead)
def update_filter(filter_id: uuid.UUID, body: FilterDefinitionBody, svc: BuilderServiceDep) -> FilterDefinitionRead:
    return svc.update_filter(filter_id, body)


@router.delete("/dashboard-filters/{filter_id}", status_code=204)
def delete_filter(filter_id: uuid.UUID, svc: BuilderServiceDep) -> Response:
    svc.delete_filter(filter_id)
    return Response(status_code=204)


@router.put("/dashboard-pages/{page_id}/layout", response_model=PageRead)
def update_page_layout(page_id: uuid.UUID, body: PageLayoutUpdate, svc: BuilderServiceDep) -> PageRead:
    return svc.update_page_layout(page_id, body)
