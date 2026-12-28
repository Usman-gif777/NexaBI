"""API schemas for AI dashboard generation/validation/apply. The draft carries REAL ids that the server
resolved from aliases; it is re-validated against the project on every validate/apply, never trusted."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.bi_engine.schemas.requests import KPIBody
from app.modules.dashboard_engine.schemas.api import WidgetResult
from app.modules.dashboard_engine.schemas.builder import FilterDefinitionBody
from app.modules.dashboard_engine.schemas.config import (
    LayoutConfiguration,
    Visualization,
    WidgetBody,
)

MAX_REQUEST_CHARS = 2000


class ProposedWidget(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    visualization_type: Visualization
    title: str = Field(min_length=1, max_length=160)
    worksheet_id: uuid.UUID
    # Exactly one of: a ready widget (charts, tables, existing-KPI cards) or a NEW KPI definition to create.
    body: WidgetBody | None = None
    new_kpi: KPIBody | None = None
    summary: str = ""  # plain-language description of what it calculates
    notes: list[str] = []
    layout: LayoutConfiguration | None = None


class ProposedPage(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    widgets: list[ProposedWidget] = Field(default_factory=list, max_length=60)


class ProposedFilter(FilterDefinitionBody):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)


class DashboardDraft(BaseModel):
    project_id: uuid.UUID
    data_source_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    pages: list[ProposedPage] = Field(min_length=1, max_length=50)
    filters: list[ProposedFilter] = Field(default_factory=list, max_length=50)

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title must not be blank.")
        return v


class AIIssue(BaseModel):
    severity: Literal["error", "warning"]
    code: str
    message: str
    page_index: int | None = None
    widget_index: int | None = None
    widget_title: str | None = None


class ContextInfo(BaseModel):
    """What was sent to the AI, in counts. Never the content."""

    worksheets_sent: int
    columns_sent: int
    column_names_withheld: int
    token_estimate: int
    truncated: bool
    warnings: list[str] = []


class UsageMeta(BaseModel):
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    estimated_cost_usd: Decimal | None
    duration_ms: int
    attempts: int
    cost_is_estimate: bool = True


GenerationStatus = Literal["ready", "partial", "needs_clarification", "unsupported", "refused"]


class GenerateRequest(BaseModel):
    project_id: uuid.UUID
    data_source_id: uuid.UUID | None = None
    worksheet_ids: list[uuid.UUID] = Field(default_factory=list, max_length=12)
    request: str = Field(min_length=1, max_length=MAX_REQUEST_CHARS)
    conversation_id: uuid.UUID | None = None
    include_sensitive_column_names: bool = False

    @field_validator("request")
    @classmethod
    def _r(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Describe the dashboard you want.")
        return v


class GenerationResult(BaseModel):
    status: GenerationStatus
    message: str
    draft: DashboardDraft | None = None
    clarification_questions: list[str] = []
    assumptions: list[str] = []
    warnings: list[str] = []
    unsupported: list[str] = []
    issues: list[AIIssue] = []
    context: ContextInfo | None = None
    usage: UsageMeta | None = None
    preview: list[WidgetResult] = []
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None


class ValidateRequest(BaseModel):
    draft: DashboardDraft
    preview: bool = True


class ValidationResult(BaseModel):
    valid: bool  # no errors: safe to apply as is
    draft: DashboardDraft  # re-resolved: widgets that failed are still listed in `issues`, kept in the draft
    issues: list[AIIssue]
    warnings: list[str] = []
    preview: list[WidgetResult] = []


class ApplyRequest(BaseModel):
    draft: DashboardDraft
    # Partly valid drafts are never applied silently: the user must choose to leave the failing widgets out.
    drop_invalid_widgets: bool = False
    conversation_id: uuid.UUID | None = None


class ApplyResult(BaseModel):
    dashboard_id: uuid.UUID
    name: str
    status: Literal["draft"] = "draft"
    page_count: int
    widget_count: int
    created_kpis: list[str] = []
    dropped_widgets: list[str] = []
    warnings: list[str] = []


class MessageRead(BaseModel):
    id: uuid.UUID
    seq: int
    role: Literal["user", "assistant"]
    message_type: str
    content: str
    meta: dict | None = None
    status: Literal["success", "error"]
    created_at: datetime


class ConversationSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    dashboard_id: uuid.UUID | None
    kind: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationRead(ConversationSummary):
    messages: list[MessageRead]


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    total: int
    page: int
    page_size: int
