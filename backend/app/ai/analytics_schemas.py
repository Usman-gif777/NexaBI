"""API schemas for conversational BI and insights. Numbers here always come from the BI engine."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.dashboard_schemas import ContextInfo, ProposedWidget, UsageMeta


class ResolvedFilter(BaseModel):
    field_id: str
    operator: str
    value: str | int | float | bool | None = None
    value_to: str | int | float | bool | None = None


class ResolvedMeasure(BaseModel):
    field_id: str | None = None
    aggregation: str


class ResolvedIntent(BaseModel):
    """An intent after every alias was mapped back to real ids and validated. This, not the model output, is
    what the BI engine runs, and what a follow-up question builds on."""

    intent: Literal["single_metric", "grouped", "ranking", "distribution", "time_series", "comparison", "kpi_explanation"]
    worksheet_id: uuid.UUID
    measure: ResolvedMeasure | None = None
    dimension_id: str | None = None
    date_field_id: str | None = None
    date_grain: str | None = None
    sort_dir: Literal["asc", "desc"] | None = None
    limit: int | None = None
    comparison: str | None = None
    period: str | None = None
    kpi_id: uuid.UUID | None = None
    filters: list[ResolvedFilter] = Field(default_factory=list)


class AnswerRow(BaseModel):
    label: str | None
    is_empty: bool = False
    value: str | None
    display: str | None
    records: int | None = None


class AnswerComparison(BaseModel):
    current_label: str
    current_display: str | None
    previous_label: str
    previous_display: str | None
    difference_display: str | None
    percentage_change_display: str | None
    period_source: str


class VerifiedAnswer(BaseModel):
    """Everything needed to check an answer: what was asked of the engine and what it returned."""

    source: Literal["bi_engine"] = "bi_engine"
    intent: str
    metric: str
    aggregation: str | None
    worksheet: str
    dimension: str | None = None
    filters: list[str] = []
    period: str | None = None
    definition: str
    status: Literal["ok", "warning", "no_data", "undefined"]
    value: str | None = None
    display: str | None = None
    rows: list[AnswerRow] = []
    total_groups: int | None = None
    groups_truncated: bool = False
    comparison: AnswerComparison | None = None
    records_total: int
    records_in_scope: int
    records_with_value: int
    records_excluded: int
    missing_note: str | None = None
    warnings: list[str] = []
    formula: str = ""


class Explanation(BaseModel):
    summary: str
    notes: list[str] = []
    source: Literal["ai", "template"]


ChatStatus = Literal["answered", "needs_clarification", "unsupported", "refused"]


class ChatRequest(BaseModel):
    project_id: uuid.UUID
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: uuid.UUID | None = None
    data_source_id: uuid.UUID | None = None
    worksheet_ids: list[uuid.UUID] = Field(default_factory=list, max_length=6)
    include_sensitive_column_names: bool = False


class ChatResult(BaseModel):
    status: ChatStatus
    message: str
    answer: VerifiedAnswer | None = None
    explanation: Explanation | None = None
    clarification_questions: list[str] = []
    assumptions: list[str] = []
    unsupported_reason: str | None = None
    suggested_questions: list[str] = []
    context: ContextInfo | None = None
    usage: UsageMeta | None = None
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None


InsightKind = Literal["summary", "trends", "comparison", "data_quality", "suggestions"]


class InsightsRequest(BaseModel):
    project_id: uuid.UUID
    worksheet_id: uuid.UUID
    kind: InsightKind = "summary"
    conversation_id: uuid.UUID | None = None


class InsightFact(BaseModel):
    id: str
    label: str
    value: str
    detail: str | None = None


class InsightText(BaseModel):
    text: str
    fact_ids: list[str] = []


class InsightsResult(BaseModel):
    status: Literal["ok", "no_facts", "refused"]
    kind: InsightKind
    worksheet: str
    headline: str = ""
    facts: list[InsightFact] = []  # verified: calculated by the BI engine
    findings: list[InsightText] = []  # AI wording of verified facts (numbers checked against `facts`)
    interpretations: list[InsightText] = []  # AI wording; possible meanings, not facts
    recommendations: list[str] = []
    data_quality: list[str] = []
    suggested_questions: list[str] = []
    suggested_widgets: list[ProposedWidget] = []
    narrative_source: Literal["ai", "none"] = "none"
    dropped_ai_items: int = 0
    warnings: list[str] = []
    usage: UsageMeta | None = None
    context: ContextInfo | None = None
    conversation_id: uuid.UUID | None = None
