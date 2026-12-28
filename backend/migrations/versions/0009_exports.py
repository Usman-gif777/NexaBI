"""exports

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("filename", sa.String(200), nullable=True),
        sa.Column("storage_key", sa.String(120), nullable=True),
        sa.Column("content_type", sa.String(80), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("dashboard_version", sa.Integer(), nullable=False),
        sa.Column("scope_label", sa.String(300), nullable=False, server_default=""),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("error_message", sa.String(300), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exports")),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], ondelete="CASCADE",
                                name=op.f("fk_exports_dashboard_id_dashboards")),
        sa.CheckConstraint("status IN ('completed', 'failed')", name="ck_exports_status_valid"),
        sa.CheckConstraint("format IN ('pdf', 'png', 'pptx', 'xlsx', 'csv')", name="ck_exports_format_valid"),
    )
    op.create_index("ix_exports_dashboard_id", "exports", ["dashboard_id"])
    op.create_index("ix_exports_expires_at", "exports", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_exports_expires_at", table_name="exports")
    op.drop_index("ix_exports_dashboard_id", table_name="exports")
    op.drop_table("exports")
