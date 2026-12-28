"""Bounded conversation storage. Holds short message text and compact structured metadata only."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.ai.dashboard_schemas import (
    ConversationList,
    ConversationRead,
    ConversationSummary,
    MessageRead,
)
from app.ai.types import ChatMessage
from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.ai import AIConversation, AIMessage
from app.repositories.ai_conversation_repository import AIConversationRepository
from app.repositories.project_repository import ProjectRepository

MAX_CONTENT_CHARS = 4000
HISTORY_CHARS = 600


class ConversationMismatchError(AppError):
    status_code = 422
    code = "conversation_mismatch"


def _now() -> datetime:
    return datetime.now(UTC)


class ConversationService:
    def __init__(self, repo: AIConversationRepository, projects: ProjectRepository, settings: Settings) -> None:
        self.repo, self.projects, self.settings = repo, projects, settings

    def start_or_get(
        self, project_id: uuid.UUID, kind: str, conversation_id: uuid.UUID | None,
        *, dashboard_id: uuid.UUID | None = None, title: str = "New conversation",
    ) -> AIConversation:
        if conversation_id is not None:
            conv = self.repo.get(conversation_id)
            if conv is None:
                raise NotFoundError(f"Conversation {conversation_id} was not found.")
            if conv.project_id != project_id or conv.kind != kind:
                raise ConversationMismatchError("That conversation belongs to a different project or feature.")
            return conv
        if self.projects.get(project_id) is None:
            raise NotFoundError(f"Project {project_id} was not found.")
        conv = AIConversation(
            project_id=project_id, dashboard_id=dashboard_id, kind=kind, title=title.strip()[:120] or "New conversation"
        )
        self.repo.add(conv)
        self.repo.commit()
        return conv

    def add(
        self, conv: AIConversation, role: str, message_type: str, content: str,
        *, meta: dict[str, Any] | None = None, status: str = "success", usage_id: uuid.UUID | None = None,
    ) -> AIMessage:
        msg = AIMessage(
            conversation_id=conv.id, seq=self.repo.next_seq(conv.id), role=role, message_type=message_type,
            content=content[:MAX_CONTENT_CHARS], meta=meta, status=status, ai_usage_id=usage_id,
        )
        self.repo.add(msg)
        conv.updated_at = _now()
        self.repo.commit()
        return msg

    def history_for_model(self, conv: AIConversation) -> list[ChatMessage]:
        """The last few turns, each cut short. Error turns are left out. Prior assistant turns are summaries
        written by NexaBI, never raw model output, so they cannot carry instructions back into the model."""
        out: list[ChatMessage] = []
        for m in self.repo.recent_messages(conv.id, self.settings.ai_max_conversation_messages):
            if m.status != "success" or m.message_type == "error":
                continue
            out.append(ChatMessage(m.role, m.content[:HISTORY_CHARS]))  # type: ignore[arg-type]
        while out and out[0].role != "user":
            out.pop(0)
        return out

    def last_meta(self, conv: AIConversation, key: str) -> Any:
        for m in reversed(self.repo.recent_messages(conv.id, 20)):
            if m.role == "assistant" and m.meta and key in m.meta:
                return m.meta[key]
        return None

    # ------------------------------------------------------------------ API --------------
    def _summary(self, c: AIConversation) -> ConversationSummary:
        return ConversationSummary(
            id=c.id, project_id=c.project_id, dashboard_id=c.dashboard_id, kind=c.kind, title=c.title,
            message_count=self.repo.count_messages(c.id), created_at=c.created_at, updated_at=c.updated_at,
        )

    def list_page(
        self, project_id: uuid.UUID | None, kind: str | None, page: int, page_size: int,
        project_ids: Sequence[uuid.UUID] | None = None,
    ) -> ConversationList:
        rows, total = self.repo.list_page(project_id, kind, offset=(page - 1) * page_size, limit=page_size, project_ids=project_ids)
        return ConversationList(items=[self._summary(c) for c in rows], total=total, page=page, page_size=page_size)

    def read(self, conversation_id: uuid.UUID) -> ConversationRead:
        c = self.repo.get(conversation_id)
        if c is None:
            raise NotFoundError(f"Conversation {conversation_id} was not found.")
        return ConversationRead(
            **self._summary(c).model_dump(),
            messages=[
                MessageRead(
                    id=m.id, seq=m.seq, role=m.role, message_type=m.message_type, content=m.content,  # type: ignore[arg-type]
                    meta=m.meta, status=m.status, created_at=m.created_at,  # type: ignore[arg-type]
                )
                for m in c.messages
            ],
        )

    def delete(self, conversation_id: uuid.UUID) -> None:
        c = self.repo.get(conversation_id)
        if c is None:
            raise NotFoundError(f"Conversation {conversation_id} was not found.")
        self.repo.delete(c)
        self.repo.commit()
