"""organizations and project membership scope

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-16

New tables plus one nullable column on projects. Existing projects stay standalone (organization_id NULL).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_organizations_name_not_blank"),
    )
    op.create_table(
        "organization_members",
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(10), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'member')", name="ck_org_members_role_valid"),
    )
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("organization_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_projects_organization_id", "organizations", ["organization_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_projects_organization_id", ["organization_id"])


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_index("ix_projects_organization_id")
        batch.drop_constraint("fk_projects_organization_id", type_="foreignkey")
        batch.drop_column("organization_id")
    op.drop_index("ix_organization_members_user_id", table_name="organization_members")
    op.drop_table("organization_members")
    op.drop_table("organizations")
