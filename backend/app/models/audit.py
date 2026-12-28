import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SecurityAudit(Base):
    """Application-wide audit trail (who did what, when, with what outcome).

    Rows never hold passwords, tokens, API keys, workbook rows or request bodies: only an action code, the acting
    account, the kind and id of the thing acted on, and the outcome.
    """

    __tablename__ = "security_audit"
    __table_args__ = (
        Index("ix_security_audit_created_at", "created_at"),
        Index("ix_security_audit_action", "action"),
        Index("ix_security_audit_actor_id", "actor_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    target_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)  # "success" | "denied" | "failed"
    status_code: Mapped[int | None] = mapped_column(nullable=True)
