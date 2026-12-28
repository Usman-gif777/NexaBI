"""widen users.totp_secret so it can hold the encrypted value

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-17

Existing plain secrets stay readable (stored values carry a prefix once encrypted) and are encrypted when next written.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: Union[str, None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.alter_column("totp_secret", existing_type=sa.String(64), type_=sa.String(255), existing_nullable=True)


def downgrade() -> None:
    # Encrypted values do not fit the old width: switch two-factor off for those accounts rather than truncate secrets.
    op.execute("UPDATE users SET totp_secret = NULL, totp_enabled = false WHERE length(totp_secret) > 64")
    op.execute("DELETE FROM mfa_recovery_codes WHERE user_id IN (SELECT id FROM users WHERE totp_enabled = false)")
    with op.batch_alter_table("users") as b:
        b.alter_column("totp_secret", existing_type=sa.String(255), type_=sa.String(64), existing_nullable=True)
