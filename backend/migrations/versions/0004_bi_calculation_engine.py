"""bi calculation engine: measure definitions, KPI definitions, field role overrides

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FORMATS = "'number', 'currency', 'percentage'"


def upgrade() -> None:
    op.create_table(
        "measure_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worksheet_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("expression", sa.Text(), nullable=False),
        sa.Column("referenced_fields", sa.JSON(), nullable=False),
        sa.Column("result_type", sa.String(20), nullable=False),
        sa.Column("format_type", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_measure_definitions"),
        sa.ForeignKeyConstraint(["worksheet_id"], ["worksheets.id"], name="fk_measure_definitions_worksheet_id", ondelete="CASCADE"),
        sa.UniqueConstraint("worksheet_id", "name", name="uq_measure_definitions_worksheet_name"),
        sa.CheckConstraint(f"format_type IN ({FORMATS})", name="ck_measure_definitions_format"),
    )
    op.create_index("ix_measure_definitions_worksheet_id", "measure_definitions", ["worksheet_id"])
    op.create_table(
        "kpi_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worksheet_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("calculation_type", sa.String(20), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("format_type", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_kpi_definitions"),
        sa.ForeignKeyConstraint(["worksheet_id"], ["worksheets.id"], name="fk_kpi_definitions_worksheet_id", ondelete="CASCADE"),
        sa.UniqueConstraint("worksheet_id", "name", name="uq_kpi_definitions_worksheet_name"),
        sa.CheckConstraint("calculation_type IN ('aggregation', 'ratio', 'comparison')", name="ck_kpi_definitions_type"),
        sa.CheckConstraint(f"format_type IN ({FORMATS})", name="ck_kpi_definitions_format"),
    )
    op.create_index("ix_kpi_definitions_worksheet_id", "kpi_definitions", ["worksheet_id"])
    op.create_table(
        "field_role_overrides",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_field_role_overrides"),
        sa.ForeignKeyConstraint(["column_id"], ["worksheet_columns.id"], name="fk_field_role_overrides_column_id", ondelete="CASCADE"),
        sa.UniqueConstraint("column_id", name="uq_field_role_overrides_column_id"),
        sa.CheckConstraint("role IN ('dimension', 'measure')", name="ck_field_role_overrides_role"),
    )


def downgrade() -> None:
    op.drop_table("field_role_overrides")
    op.drop_index("ix_kpi_definitions_worksheet_id", table_name="kpi_definitions")
    op.drop_table("kpi_definitions")
    op.drop_index("ix_measure_definitions_worksheet_id", table_name="measure_definitions")
    op.drop_table("measure_definitions")
