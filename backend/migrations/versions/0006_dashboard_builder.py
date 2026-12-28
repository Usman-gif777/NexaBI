"""dashboard builder: saved dashboard filter definitions

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dashboard_filters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=True),
        sa.Column("widget_id", sa.Uuid(), nullable=True),
        sa.Column("scope", sa.String(10), server_default="dashboard", nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("worksheet_id", sa.Uuid(), nullable=True),
        sa.Column("column_id", sa.String(64), nullable=False),
        sa.Column("filter_type", sa.String(20), nullable=False),
        sa.Column("default_value", sa.JSON(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_filters"),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], name="fk_dashboard_filters_dashboard_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["page_id"], ["dashboard_pages.id"], name="fk_dashboard_filters_page_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["widget_id"], ["dashboard_widgets.id"], name="fk_dashboard_filters_widget_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["worksheet_id"], ["worksheets.id"], name="fk_dashboard_filters_worksheet_id", ondelete="SET NULL"),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_dashboard_filters_title_not_blank"),
        sa.CheckConstraint("scope IN ('dashboard', 'page', 'widget')", name="ck_dashboard_filters_scope"),
        sa.CheckConstraint(
            "filter_type IN ('select', 'multi_select', 'text', 'date_range', 'numeric_range')",
            name="ck_dashboard_filters_type",
        ),
        sa.CheckConstraint(
            "(scope = 'dashboard' AND page_id IS NULL AND widget_id IS NULL)"
            " OR (scope = 'page' AND page_id IS NOT NULL AND widget_id IS NULL)"
            " OR (scope = 'widget' AND widget_id IS NOT NULL)",
            name="ck_dashboard_filters_scope_target",
        ),
    )
    op.create_index("ix_dashboard_filters_dashboard_id", "dashboard_filters", ["dashboard_id", "position"])


def downgrade() -> None:
    op.drop_index("ix_dashboard_filters_dashboard_id", table_name="dashboard_filters")
    op.drop_table("dashboard_filters")
