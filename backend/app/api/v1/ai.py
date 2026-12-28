import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.ai.analytics_schemas import (
    ChatRequest,
    ChatResult,
    InsightsRequest,
    InsightsResult,
)
from app.ai.dashboard_schemas import (
    ApplyRequest,
    ApplyResult,
    ConversationList,
    ConversationRead,
    GenerateRequest,
    GenerationResult,
    ValidateRequest,
    ValidationResult,
)
from app.ai.edit_schemas import EditProposal, EditRequest
from app.ai.schemas import (
    AIAvailability,
    AIStatusRead,
    ConnectionTestResult,
    Period,
    UsageHistoryPage,
    UsageRead,
)
from app.api.deps import (
    AIServiceDep,
    AnalyticsServiceDep,
    ConversationServiceDep,
    DashboardAIServiceDep,
    EditServiceDep,
)
from app.api.guard import AccessServiceDep, CurrentUser

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/availability", response_model=AIAvailability)
def ai_availability(service: AIServiceDep) -> AIAvailability:
    """Any signed-in user: can the AI features be used right now? Nothing else about the configuration."""
    return service.availability()


@router.get("/status", response_model=AIStatusRead)
def ai_status(service: AIServiceDep) -> AIStatusRead:
    return service.status()


@router.post("/test-connection", response_model=ConnectionTestResult)
def test_connection(service: AIServiceDep) -> ConnectionTestResult:
    """Explicit, user-initiated. Expected failures come back as ok=false, not as HTTP errors."""
    return service.test_connection()


@router.get("/usage", response_model=UsageRead)
def ai_usage(service: AIServiceDep, period: Period = "month") -> UsageRead:
    return service.usage.usage(period)


@router.get("/usage/history", response_model=UsageHistoryPage)
def ai_usage_history(
    service: AIServiceDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status: Literal["success", "error", "blocked"] | None = None,
) -> UsageHistoryPage:
    return service.usage.history(page, page_size, status)


# ------------------------------------------------------------------ conversational BI (6B)
@router.post("/chat", response_model=ChatResult)
def chat(body: ChatRequest, svc: AnalyticsServiceDep) -> ChatResult:
    """Question -> validated intent -> BI engine -> verified answer. The model never calculates."""
    return svc.chat(body)


@router.post("/insights", response_model=InsightsResult)
def insights(body: InsightsRequest, svc: AnalyticsServiceDep) -> InsightsResult:
    """Facts come from the BI engine; AI wording is checked against them and clearly separated."""
    return svc.insights(body)


# ------------------------------------------------------------------ conversational editing (6C)
@router.post("/dashboard/edit", response_model=EditProposal)
def edit_dashboard(body: EditRequest, svc: EditServiceDep) -> EditProposal:
    """Proposes validated changes to the editor's draft. Saves nothing; the editor's own Save does that."""
    return svc.edit(body)


# ------------------------------------------------------------------ dashboard generation (6A)
@router.post("/dashboard/generate", response_model=GenerationResult)
def generate_dashboard(body: GenerateRequest, svc: DashboardAIServiceDep) -> GenerationResult:
    """One AI call. Returns a validated, previewed DRAFT; nothing is saved."""
    return svc.generate(body)


@router.post("/dashboard/validate", response_model=ValidationResult)
def validate_dashboard(body: ValidateRequest, svc: DashboardAIServiceDep) -> ValidationResult:
    """Re-validates a (possibly edited) draft with the existing engines and previews it. Makes no AI call."""
    return svc.validate(body)


@router.post("/dashboard/apply", response_model=ApplyResult, status_code=201)
def apply_dashboard(body: ApplyRequest, svc: DashboardAIServiceDep) -> ApplyResult:
    """Creates a NEW draft dashboard through the existing services. Never overwrites, never publishes."""
    return svc.apply(body)


# ------------------------------------------------------------------ conversations
@router.get("/conversations", response_model=ConversationList)
def list_conversations(
    svc: ConversationServiceDep,
    user: CurrentUser,
    access: AccessServiceDep,
    project_id: uuid.UUID | None = None,
    kind: Literal["dashboard_builder", "chat", "editing"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ConversationList:
    return svc.list_page(project_id, kind, page, page_size, access.visible_project_ids(user.id))


@router.get("/conversations/{conversation_id}", response_model=ConversationRead)
def get_conversation(conversation_id: uuid.UUID, svc: ConversationServiceDep) -> ConversationRead:
    return svc.read(conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, svc: ConversationServiceDep) -> Response:
    svc.delete(conversation_id)
    return Response(status_code=204)
