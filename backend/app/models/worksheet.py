import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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
from app.models.data_source import DataSource


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class Worksheet(Base):
    """One sheet of a workbook (or the single logical sheet of a CSV)."""

    __tablename__ = "worksheets"
    __table_args__ = (
        UniqueConstraint("data_source_id", "name", name="uq_worksheets_source_name"),
        UniqueConstraint("data_source_id", "position", name="uq_worksheets_source_position"),
        CheckConstraint("header_source IN ('detected', 'manual')", name="ck_worksheets_header_source"),
        CheckConstraint("status IN ('pending', 'processed', 'empty', 'failed')", name="ck_worksheets_status"),
        Index("ix_worksheets_data_source_id", "data_source_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_header_row: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0 = no header
    header_row: Mapped[int | None] = mapped_column(Integer, nullable=True)  # effective; 0 = no header
    header_source: Mapped[str] = mapped_column(String(10), nullable=False, default="detected")
    header_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_header_confirmation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    header_detection: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_columns: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    data_source: Mapped[DataSource] = relationship(back_populates="worksheets")
    columns: Mapped[list["WorksheetColumn"]] = relationship(
        back_populates="worksheet", cascade="all, delete-orphan", order_by="WorksheetColumn.position"
    )
    profile: Mapped["WorksheetProfile | None"] = relationship(
        back_populates="worksheet", cascade="all, delete-orphan", uselist=False
    )


class WorksheetColumn(Base):
    __tablename__ = "worksheet_columns"
    __table_args__ = (
        UniqueConstraint("worksheet_id", "position", name="uq_worksheet_columns_position"),
        Index("ix_worksheet_columns_worksheet_id", "worksheet_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    worksheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-based absolute sheet column
    column_reference: Mapped[str] = mapped_column(String(10), nullable=False)
    original_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_blank_header: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_duplicate_header: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    inferred_type: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_type: Mapped[str] = mapped_column(String(20), nullable=False)
    semantic_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    type_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    worksheet: Mapped[Worksheet] = relationship(back_populates="columns")
    profile: Mapped["ColumnProfile | None"] = relationship(
        back_populates="column", cascade="all, delete-orphan", uselist=False
    )


class WorksheetProfile(Base):
    __tablename__ = "worksheet_profiles"

    id: Mapped[uuid.UUID] = _uuid_pk()
    worksheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    total_columns: Mapped[int] = mapped_column(Integer, nullable=False)
    empty_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    empty_columns: Mapped[int] = mapped_column(Integer, nullable=False)
    non_empty_cells: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_cells: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    completeness_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    formula_cells: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uncached_formula_cells: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_cells: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_indicators: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    profiled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    worksheet: Mapped[Worksheet] = relationship(back_populates="profile")


class ColumnProfile(Base):
    __tablename__ = "column_profiles"

    id: Mapped[uuid.UUID] = _uuid_pk()
    column_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheet_columns.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    non_empty_count: Mapped[int] = mapped_column(Integer, nullable=False)
    empty_count: Mapped[int] = mapped_column(Integer, nullable=False)
    null_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    distinct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    unique_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    duplicate_values: Mapped[int] = mapped_column(Integer, nullable=False)
    min_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    sum_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    earliest: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    latest: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sample_values: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    additional_statistics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    column: Mapped[WorksheetColumn] = relationship(back_populates="profile")


__all__ = ["ColumnProfile", "Text", "Worksheet", "WorksheetColumn", "WorksheetProfile"]
