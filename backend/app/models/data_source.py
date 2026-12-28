import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.project import Project


class DataSourceStatus(str, enum.Enum):
    UPLOADED = "uploaded"  # stored, not yet analysed
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    PARTIALLY_PROCESSED = "partially_processed"  # some worksheets failed
    FAILED = "failed"


STATUS_VALUES = ", ".join(f"'{s.value}'" for s in DataSourceStatus)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DataSource(Base):
    """Metadata for an uploaded file. File bytes live in managed storage, never in the database."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint("file_size > 0", name="ck_data_sources_size_positive"),
        CheckConstraint(f"status IN ({STATUS_VALUES})", name="ck_data_sources_status_valid"),
        UniqueConstraint("project_id", "content_hash", name="uq_data_sources_project_hash"),
        Index("ix_data_sources_project_id", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(100), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(10), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(150), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DataSourceStatus.UPLOADED.value, server_default="uploaded"
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    project: Mapped[Project] = relationship(back_populates="data_sources")
    worksheets: Mapped[list["Worksheet"]] = relationship(  # noqa: F821
        back_populates="data_source",
        cascade="all, delete-orphan",
        order_by="Worksheet.position",
    )

    @property
    def worksheet_count(self) -> int:
        return len(self.worksheets)

    @property
    def project_name(self) -> str:
        return self.project.name
