"""application-wide security audit trail

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-13

Adds one new table; no existing data is touched.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "security_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_kind", sa.String(30), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("outcome", sa.String(10), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
    )
    op.create_index("ix_security_audit_created_at", "security_audit", ["created_at"])
    op.create_index("ix_security_audit_action", "security_audit", ["action"])
    op.create_index("ix_security_audit_actor_id", "security_audit", ["actor_id"])


def downgrade() -> None:
    op.drop_index("ix_security_audit_actor_id", table_name="security_audit")
    op.drop_index("ix_security_audit_action", table_name="security_audit")
    op.drop_index("ix_security_audit_created_at", table_name="security_audit")
    op.drop_table("security_audit")
