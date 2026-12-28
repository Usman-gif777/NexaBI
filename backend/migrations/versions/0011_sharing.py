"""dashboard sharing: user shares, public links, access audit

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-05
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dashboard_shares",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("shared_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_shares"),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], name="fk_dashboard_shares_dashboard_id_dashboards", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_dashboard_shares_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by"], ["users.id"], name="fk_dashboard_shares_shared_by_users", ondelete="SET NULL"),
        sa.UniqueConstraint("dashboard_id", "user_id", name="uq_dashboard_shares_dashboard_user"),
        sa.CheckConstraint("role IN ('viewer', 'editor')", name="ck_dashboard_shares_role_valid"),
    )
    op.create_index("ix_dashboard_shares_user_id", "dashboard_shares", ["user_id"])
    op.create_table(
        "dashboard_share_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("password_hash", sa.String(255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("access_count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_share_links"),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], name="fk_dashboard_share_links_dashboard_id_dashboards", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_dashboard_share_links_created_by_users", ondelete="SET NULL"),
        sa.UniqueConstraint("token_hash", name="uq_dashboard_share_links_token_hash"),
    )
    op.create_index("ix_dashboard_share_links_dashboard_id", "dashboard_share_links", ["dashboard_id"])
    op.create_table(
        "dashboard_access_audit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("link_id", sa.Uuid(), nullable=True),
        sa.Column("detail", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_access_audit"),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], name="fk_dashboard_access_audit_dashboard_id_dashboards", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_dashboard_access_audit_actor_user_id_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], name="fk_dashboard_access_audit_target_user_id_users", ondelete="SET NULL"),
    )
    op.create_index("ix_dashboard_access_audit_dashboard_created", "dashboard_access_audit", ["dashboard_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_dashboard_access_audit_dashboard_created", table_name="dashboard_access_audit")
    op.drop_table("dashboard_access_audit")
    op.drop_index("ix_dashboard_share_links_dashboard_id", table_name="dashboard_share_links")
    op.drop_table("dashboard_share_links")
    op.drop_index("ix_dashboard_shares_user_id", table_name="dashboard_shares")
    op.drop_table("dashboard_shares")
