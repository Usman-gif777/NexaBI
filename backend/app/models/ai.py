import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class DecimalText(TypeDecorator[Decimal]):
    """Exact decimals stored as text: portable (SQLite has no decimal type) and free of float rounding."""

    impl = String(32)
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Any) -> str | None:
        return None if value is None else format(value, "f")

    def process_result_value(self, value: str | None, dialect: Any) -> Decimal | None:
        return None if value is None else Decimal(value)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AIUsage(Base):
    """One row per provider request (or per request refused locally). Deliberately minimal: no prompts, no
    responses, no workbook data, no credentials."""

    __tablename__ = "ai_usage"
    __table_args__ = (
        CheckConstraint("status IN ('success', 'error', 'blocked')", name="ck_ai_usage_status"),
        CheckConstraint(
            "(prompt_tokens IS NULL OR prompt_tokens >= 0)"
            " AND (completion_tokens IS NULL OR completion_tokens >= 0)"
            " AND (total_tokens IS NULL OR total_tokens >= 0)"
            " AND (cached_prompt_tokens IS NULL OR cached_prompt_tokens >= 0)",
            name="ck_ai_usage_tokens_non_negative",
        ),
        Index("ix_ai_usage_created_at", "created_at"),
        Index("ix_ai_usage_user_id", "user_id"),
        Index("ix_ai_usage_status_created_at", "status", "created_at"),
        Index("ix_ai_usage_request_type_created_at", "request_type", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    request_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # Who made the request (NULL = before accounts existed, or a system action). Only administrators see rows of others.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    # Exactly what the provider reported; NULL = not reported (never stored as 0).
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_reported: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(DecimalText, nullable=True)
    pricing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    request_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class AIConversation(Base):
    """A bounded chat thread tied to a project (and optionally a dashboard). Holds short message text and
    compact verified-result summaries only: never workbook rows, full result sets, provider responses or keys."""

    __tablename__ = "ai_conversations"
    __table_args__ = (
        CheckConstraint("kind IN ('dashboard_builder', 'chat', 'editing')", name="ck_ai_conversations_kind_valid"),
        Index("ix_ai_conversations_project_updated", "project_id", "updated_at"),
        Index("ix_ai_conversations_dashboard_id", "dashboard_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    dashboard_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dashboards.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="New conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    messages: Mapped[list["AIMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="AIMessage.seq"
    )


class AIMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role_valid"),
        CheckConstraint("status IN ('success', 'error')", name="ck_ai_messages_status_valid"),
        Index("ix_ai_messages_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    message_type: Mapped[str] = mapped_column(String(30), nullable=False, default="text")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="success")
    ai_usage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_usage.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    conversation: Mapped[AIConversation] = relationship(back_populates="messages")
