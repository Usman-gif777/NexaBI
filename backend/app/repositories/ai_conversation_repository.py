import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.ai import AIConversation, AIMessage


class AIConversationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, conversation_id: uuid.UUID) -> AIConversation | None:
        return self.db.get(AIConversation, conversation_id)

    def add(self, obj: AIConversation | AIMessage) -> None:
        self.db.add(obj)

    def list_page(
        self, project_id: uuid.UUID | None, kind: str | None, *, offset: int, limit: int,
        project_ids: Sequence[uuid.UUID] | None = None,
    ) -> tuple[Sequence[AIConversation], int]:
        where = []
        if project_ids is not None:
            where.append(AIConversation.project_id.in_(project_ids))
        if project_id is not None:
            where.append(AIConversation.project_id == project_id)
        if kind is not None:
            where.append(AIConversation.kind == kind)
        total = self.db.scalar(select(func.count()).select_from(AIConversation).where(*where)) or 0
        rows = self.db.scalars(
            select(AIConversation).where(*where).order_by(AIConversation.updated_at.desc()).offset(offset).limit(limit)
        ).all()
        return rows, total

    def next_seq(self, conversation_id: uuid.UUID) -> int:
        return (self.db.scalar(select(func.max(AIMessage.seq)).where(AIMessage.conversation_id == conversation_id)) or 0) + 1

    def recent_messages(self, conversation_id: uuid.UUID, limit: int) -> list[AIMessage]:
        rows = self.db.scalars(
            select(AIMessage).where(AIMessage.conversation_id == conversation_id)
            .order_by(AIMessage.seq.desc()).limit(limit)
        ).all()
        return list(reversed(rows))

    def count_messages(self, conversation_id: uuid.UUID) -> int:
        return self.db.scalar(select(func.count()).select_from(AIMessage).where(AIMessage.conversation_id == conversation_id)) or 0

    def delete(self, conversation: AIConversation) -> None:
        self.db.execute(delete(AIMessage).where(AIMessage.conversation_id == conversation.id))
        self.db.delete(conversation)

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
