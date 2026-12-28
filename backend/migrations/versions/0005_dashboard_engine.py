"""dashboard engine: dashboards, dashboard pages, dashboard widgets

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-27
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dashboards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("generation_config", sa.JSON(), nullable=True),
        sa.Column("config_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("last_generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboards"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_dashboards_project_id", ondelete="CASCADE"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_dashboards_name_not_blank"),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_dashboards_status_valid"),
    )
    op.create_index("ix_dashboards_project_id", "dashboards", ["project_id"])
    op.create_index("ix_dashboards_updated_at", "dashboards", ["updated_at"])
    op.create_table(
        "dashboard_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_pages"),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], name="fk_dashboard_pages_dashboard_id", ondelete="CASCADE"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_dashboard_pages_name_not_blank"),
    )
    op.create_index("ix_dashboard_pages_dashboard_id", "dashboard_pages", ["dashboard_id", "position"])
    op.create_table(
        "dashboard_widgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_page_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("widget_type", sa.String(10), nullable=False),
        sa.Column("visualization_type", sa.String(20), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("layout_configuration", sa.JSON(), nullable=False),
        sa.Column("source_worksheet_id", sa.Uuid(), nullable=True),
        sa.Column("source_definition", sa.JSON(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_widgets"),
        sa.ForeignKeyConstraint(["dashboard_page_id"], ["dashboard_pages.id"], name="fk_dashboard_widgets_page_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_worksheet_id"], ["worksheets.id"], name="fk_dashboard_widgets_worksheet_id", ondelete="SET NULL"),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_dashboard_widgets_title_not_blank"),
        sa.CheckConstraint("widget_type IN ('kpi', 'chart', 'table')", name="ck_dashboard_widgets_type"),
    )
    op.create_index("ix_dashboard_widgets_page_id", "dashboard_widgets", ["dashboard_page_id", "position"])
    op.create_index("ix_dashboard_widgets_worksheet_id", "dashboard_widgets", ["source_worksheet_id"])


def downgrade() -> None:
    op.drop_index("ix_dashboard_widgets_worksheet_id", table_name="dashboard_widgets")
    op.drop_index("ix_dashboard_widgets_page_id", table_name="dashboard_widgets")
    op.drop_table("dashboard_widgets")
    op.drop_index("ix_dashboard_pages_dashboard_id", table_name="dashboard_pages")
    op.drop_table("dashboard_pages")
    op.drop_index("ix_dashboards_updated_at", table_name="dashboards")
    op.drop_index("ix_dashboards_project_id", table_name="dashboards")
    op.drop_table("dashboards")
