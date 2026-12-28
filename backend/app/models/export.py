import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Export(Base):
    """A generated export file. Holds metadata only; the file itself lives in managed storage under a server-made key
    and is removed when the row expires. Never exposes the key or any path."""

    __tablename__ = "exports"
    __table_args__ = (
        CheckConstraint("status IN ('completed', 'failed')", name="ck_exports_status_valid"),
        CheckConstraint("format IN ('pdf', 'png', 'pptx', 'xlsx', 'csv')", name="ck_exports_format_valid"),
        Index("ix_exports_dashboard_id", "dashboard_id"),
        Index("ix_exports_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dashboard_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("dashboards.id", ondelete="CASCADE"), nullable=False)
    format: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    filename: Mapped[str | None] = mapped_column(String(200), nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dashboard_version: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_label: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
