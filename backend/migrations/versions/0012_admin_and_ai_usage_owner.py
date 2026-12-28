"""users.is_admin and ai_usage.user_id (privacy of AI usage records)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-09

The oldest existing account becomes the administrator, so an upgraded installation is never left without one.
Existing usage rows keep user_id NULL: only administrators can see them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("is_admin", sa.Boolean(), nullable=False, server_default="0"))
    with op.batch_alter_table("ai_usage") as batch:
        batch.add_column(sa.Column("user_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_ai_usage_user_id", "users", ["user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_ai_usage_user_id", ["user_id"])
    bind = op.get_bind()
    oldest = bind.execute(sa.text("SELECT id FROM users ORDER BY created_at ASC, id ASC LIMIT 1")).fetchone()
    if oldest is not None:
        bind.execute(sa.text("UPDATE users SET is_admin = 1 WHERE id = :id"), {"id": oldest[0]})


def downgrade() -> None:
    with op.batch_alter_table("ai_usage") as batch:
        batch.drop_index("ix_ai_usage_user_id")
        batch.drop_constraint("fk_ai_usage_user_id", type_="foreignkey")
        batch.drop_column("user_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("is_admin")
