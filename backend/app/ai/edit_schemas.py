"""API schemas for conversational dashboard editing. The proposal is a document the editor can load as a draft."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.dashboard_schemas import ContextInfo, UsageMeta
from app.modules.dashboard_engine.schemas.api import WidgetResult
from app.modules.dashboard_engine.schemas.builder import DocumentSave


class EditRequest(BaseModel):
    dashboard_id: uuid.UUID
    instruction: str = Field(min_length=1, max_length=1000)
    # The editor's CURRENT draft (it may hold unsaved changes). It is untrusted: the server re-validates every
    # widget the AI touches, and the normal Save validates the whole document again.
    document: DocumentSave
    conversation_id: uuid.UUID | None = None


class EditChange(BaseModel):
    index: int
    action: str
    description: str
    status: Literal["applied", "rejected"]
    code: str | None = None
    reason: str | None = None
    widget_title: str | None = None
    destructive: bool = False


EditStatus = Literal["ready", "partial", "needs_clarification", "unsupported", "refused"]


class EditProposal(BaseModel):
    status: EditStatus
    message: str
    changes: list[EditChange] = []
    document: DocumentSave | None = None  # the whole document with the applied changes; null when nothing applies
    changed_widget_ids: list[uuid.UUID] = []
    preview: list[WidgetResult] = []
    assumptions: list[str] = []
    clarification_questions: list[str] = []
    unsupported: list[str] = []
    warnings: list[str] = []
    context: ContextInfo | None = None
    usage: UsageMeta | None = None
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
