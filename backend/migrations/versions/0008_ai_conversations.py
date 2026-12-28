"""ai conversations and messages

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-02
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_conversations")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE",
                                name=op.f("fk_ai_conversations_project_id_projects")),
        sa.ForeignKeyConstraint(["dashboard_id"], ["dashboards.id"], ondelete="SET NULL",
                                name=op.f("fk_ai_conversations_dashboard_id_dashboards")),
        sa.CheckConstraint("kind IN ('dashboard_builder', 'chat', 'editing')", name="ck_ai_conversations_kind_valid"),
    )
    op.create_index("ix_ai_conversations_project_updated", "ai_conversations", ["project_id", "updated_at"])
    op.create_index("ix_ai_conversations_dashboard_id", "ai_conversations", ["dashboard_id"])
    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("message_type", sa.String(30), nullable=False, server_default="text"),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="success"),
        sa.Column("ai_usage_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_messages")),
        sa.ForeignKeyConstraint(["conversation_id"], ["ai_conversations.id"], ondelete="CASCADE",
                                name=op.f("fk_ai_messages_conversation_id_ai_conversations")),
        sa.ForeignKeyConstraint(["ai_usage_id"], ["ai_usage.id"], ondelete="SET NULL",
                                name=op.f("fk_ai_messages_ai_usage_id_ai_usage")),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role_valid"),
        sa.CheckConstraint("status IN ('success', 'error')", name="ck_ai_messages_status_valid"),
    )
    op.create_index("ix_ai_messages_conversation_created", "ai_messages", ["conversation_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_messages_conversation_created", table_name="ai_messages")
    op.drop_table("ai_messages")
    op.drop_index("ix_ai_conversations_dashboard_id", table_name="ai_conversations")
    op.drop_index("ix_ai_conversations_project_updated", table_name="ai_conversations")
    op.drop_table("ai_conversations")
