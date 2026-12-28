import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class MeasureDefinition(Base):
    """A reusable row-level calculated measure. Stores the definition only, never results."""

    __tablename__ = "measure_definitions"
    __table_args__ = (
        UniqueConstraint("worksheet_id", "name", name="uq_measure_definitions_worksheet_name"),
        CheckConstraint("format_type IN ('number', 'currency', 'percentage')", name="ck_measure_definitions_format"),
        Index("ix_measure_definitions_worksheet_id", "worksheet_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    worksheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    expression: Mapped[str] = mapped_column(Text, nullable=False)
    referenced_fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    result_type: Mapped[str] = mapped_column(String(20), nullable=False, default="decimal")
    format_type: Mapped[str] = mapped_column(String(20), nullable=False, default="number")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class KPIDefinition(Base):
    __tablename__ = "kpi_definitions"
    __table_args__ = (
        UniqueConstraint("worksheet_id", "name", name="uq_kpi_definitions_worksheet_name"),
        CheckConstraint(
            "calculation_type IN ('aggregation', 'ratio', 'comparison')", name="ck_kpi_definitions_type"
        ),
        CheckConstraint("format_type IN ('number', 'currency', 'percentage')", name="ck_kpi_definitions_format"),
        Index("ix_kpi_definitions_worksheet_id", "worksheet_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    worksheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    calculation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    format_type: Mapped[str] = mapped_column(String(20), nullable=False, default="number")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class FieldRoleOverride(Base):
    """User choice of dimension/measure for one column (otherwise the suggested role applies)."""

    __tablename__ = "field_role_overrides"
    __table_args__ = (CheckConstraint("role IN ('dimension', 'measure')", name="ck_field_role_overrides_role"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    column_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("worksheet_columns.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
