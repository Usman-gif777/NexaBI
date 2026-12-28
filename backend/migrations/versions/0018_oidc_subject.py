"""single sign-on identity binding on users

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-17
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: Union[str, None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("oidc_issuer", sa.String(300), nullable=True))
        b.add_column(sa.Column("oidc_subject", sa.String(255), nullable=True))
        b.create_index("ix_users_oidc_identity", ["oidc_issuer", "oidc_subject"])


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_index("ix_users_oidc_identity")
        b.drop_column("oidc_subject")
        b.drop_column("oidc_issuer")
