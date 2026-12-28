import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Dashboard(Base):
    """A dashboard is a structured, editable object. It stores definitions and layout, never result data."""

    __tablename__ = "dashboards"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_dashboards_name_not_blank"),
        CheckConstraint("status IN ('draft', 'published')", name="ck_dashboards_status_valid"),
        Index("ix_dashboards_project_id", "project_id"),
        Index("ix_dashboards_updated_at", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    # Wizard selections used to generate it (for reproduction); NOT calculation results.
    generation_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    last_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    pages: Mapped[list["DashboardPage"]] = relationship(
        back_populates="dashboard",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DashboardPage.position",
    )
    filters: Mapped[list["DashboardFilterDef"]] = relationship(
        back_populates="dashboard",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DashboardFilterDef.position",
    )


class DashboardPage(Base):
    __tablename__ = "dashboard_pages"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_dashboard_pages_name_not_blank"),
        Index("ix_dashboard_pages_dashboard_id", "dashboard_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dashboard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dashboards.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    dashboard: Mapped[Dashboard] = relationship(back_populates="pages")
    widgets: Mapped[list["DashboardWidget"]] = relationship(
        back_populates="page",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DashboardWidget.position",
    )


class DashboardWidget(Base):
    """`source_definition` = what to calculate (references Phase 3 definitions); `configuration` = presentation."""

    __tablename__ = "dashboard_widgets"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_dashboard_widgets_title_not_blank"),
        CheckConstraint("widget_type IN ('kpi', 'chart', 'table')", name="ck_dashboard_widgets_type"),
        Index("ix_dashboard_widgets_page_id", "dashboard_page_id", "position"),
        Index("ix_dashboard_widgets_worksheet_id", "source_worksheet_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dashboard_page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dashboard_pages.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    widget_type: Mapped[str] = mapped_column(String(10), nullable=False)
    visualization_type: Mapped[str] = mapped_column(String(20), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    layout_configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # SET NULL keeps the widget (and its definition snapshot) when the worksheet disappears;
    # the viewer then reports the source as unavailable instead of drawing anything.
    source_worksheet_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="SET NULL"), nullable=True
    )
    source_definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    page: Mapped[DashboardPage] = relationship(back_populates="widgets")


class DashboardFilterDef(Base):
    """A saved dashboard filter definition (the control), never a selected value's data.

    `scope` decides where it applies: the whole dashboard, one page, or one widget.
    `default_value` is the optional preset selection (validated by the service).
    """

    __tablename__ = "dashboard_filters"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_dashboard_filters_title_not_blank"),
        CheckConstraint("scope IN ('dashboard', 'page', 'widget')", name="ck_dashboard_filters_scope"),
        CheckConstraint(
            "filter_type IN ('select', 'multi_select', 'text', 'date_range', 'numeric_range')",
            name="ck_dashboard_filters_type",
        ),
        CheckConstraint(
            "(scope = 'dashboard' AND page_id IS NULL AND widget_id IS NULL)"
            " OR (scope = 'page' AND page_id IS NOT NULL AND widget_id IS NULL)"
            " OR (scope = 'widget' AND widget_id IS NOT NULL)",
            name="ck_dashboard_filters_scope_target",
        ),
        Index("ix_dashboard_filters_dashboard_id", "dashboard_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dashboard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dashboards.id", ondelete="CASCADE"), nullable=False
    )
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("dashboard_pages.id", ondelete="CASCADE"), nullable=True
    )
    widget_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("dashboard_widgets.id", ondelete="CASCADE"), nullable=True
    )
    scope: Mapped[str] = mapped_column(String(10), nullable=False, default="dashboard", server_default="dashboard")
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    # SET NULL keeps the definition when the worksheet disappears; validation then reports it.
    worksheet_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("worksheets.id", ondelete="SET NULL"), nullable=True
    )
    column_id: Mapped[str] = mapped_column(String(64), nullable=False)
    filter_type: Mapped[str] = mapped_column(String(20), nullable=False)
    default_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    dashboard: Mapped[Dashboard] = relationship(back_populates="filters")
