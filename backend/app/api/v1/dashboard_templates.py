from fastapi import APIRouter

from app.api.deps import TemplateServiceDep
from app.modules.dashboard_engine.schemas.api import DashboardRead
from app.modules.dashboard_engine.templates.service import (
    TemplateOut,
    TemplatePreview,
    TemplateRequest,
)

router = APIRouter(tags=["dashboard-templates"])


@router.get("/dashboard-templates", response_model=list[TemplateOut])
def list_templates(svc: TemplateServiceDep) -> list[TemplateOut]:
    return svc.catalog()


@router.post("/dashboard-templates/{template_id}/preview", response_model=TemplatePreview)
def preview_template(template_id: str, body: TemplateRequest, svc: TemplateServiceDep) -> TemplatePreview:
    return svc.preview(template_id, body)


@router.post("/dashboard-templates/{template_id}/apply", response_model=DashboardRead, status_code=201)
def apply_template(template_id: str, body: TemplateRequest, svc: TemplateServiceDep) -> DashboardRead:
    return svc.apply(template_id, body)
