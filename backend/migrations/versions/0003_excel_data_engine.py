"""excel data engine: worksheets, columns, profiles, processing lifecycle

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-24
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_STATUSES = "'uploaded', 'pending', 'processing', 'processed', 'partially_processed', 'failed'"


def upgrade() -> None:
    # Existing rows keep status 'uploaded' (still valid); batch mode rebuilds the SQLite table.
    with op.batch_alter_table("data_sources") as batch:
        batch.drop_constraint("ck_data_sources_status_valid", type_="check")
        batch.add_column(sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("processing_error", sa.Text(), nullable=True))
        batch.add_column(sa.Column("processing_version", sa.Integer(), server_default="0", nullable=False))
        batch.create_check_constraint("ck_data_sources_status_valid", f"status IN ({NEW_STATUSES})")

    op.create_table(
        "worksheets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("data_source_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_hidden", sa.Boolean(), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("detected_header_row", sa.Integer(), nullable=True),
        sa.Column("header_row", sa.Integer(), nullable=True),
        sa.Column("header_source", sa.String(10), nullable=False),
        sa.Column("header_confidence", sa.Float(), nullable=True),
        sa.Column("needs_header_confirmation", sa.Boolean(), nullable=False),
        sa.Column("header_detection", sa.JSON(), nullable=True),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("total_columns", sa.Integer(), nullable=False),
        sa.Column("is_truncated", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_worksheets"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], name="fk_worksheets_data_source_id", ondelete="CASCADE"),
        sa.UniqueConstraint("data_source_id", "name", name="uq_worksheets_source_name"),
        sa.UniqueConstraint("data_source_id", "position", name="uq_worksheets_source_position"),
        sa.CheckConstraint("header_source IN ('detected', 'manual')", name="ck_worksheets_header_source"),
        sa.CheckConstraint("status IN ('pending', 'processed', 'empty', 'failed')", name="ck_worksheets_status"),
    )
    op.create_index("ix_worksheets_data_source_id", "worksheets", ["data_source_id"])

    op.create_table(
        "worksheet_columns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worksheet_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("column_reference", sa.String(10), nullable=False),
        sa.Column("original_name", sa.Text(), nullable=True),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("is_blank_header", sa.Boolean(), nullable=False),
        sa.Column("is_duplicate_header", sa.Boolean(), nullable=False),
        sa.Column("inferred_type", sa.String(20), nullable=False),
        sa.Column("physical_type", sa.String(20), nullable=False),
        sa.Column("semantic_type", sa.String(20), nullable=True),
        sa.Column("type_confidence", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_worksheet_columns"),
        sa.ForeignKeyConstraint(["worksheet_id"], ["worksheets.id"], name="fk_worksheet_columns_worksheet_id", ondelete="CASCADE"),
        sa.UniqueConstraint("worksheet_id", "position", name="uq_worksheet_columns_position"),
    )
    op.create_index("ix_worksheet_columns_worksheet_id", "worksheet_columns", ["worksheet_id"])

    op.create_table(
        "worksheet_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worksheet_id", sa.Uuid(), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("total_columns", sa.Integer(), nullable=False),
        sa.Column("empty_rows", sa.Integer(), nullable=False),
        sa.Column("empty_columns", sa.Integer(), nullable=False),
        sa.Column("non_empty_cells", sa.Integer(), nullable=False),
        sa.Column("missing_cells", sa.Integer(), nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False),
        sa.Column("completeness_pct", sa.Float(), nullable=True),
        sa.Column("formula_cells", sa.Integer(), nullable=False),
        sa.Column("uncached_formula_cells", sa.Integer(), nullable=False),
        sa.Column("error_cells", sa.Integer(), nullable=False),
        sa.Column("quality_indicators", sa.JSON(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("profiled_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_worksheet_profiles"),
        sa.ForeignKeyConstraint(["worksheet_id"], ["worksheets.id"], name="fk_worksheet_profiles_worksheet_id", ondelete="CASCADE"),
        sa.UniqueConstraint("worksheet_id", name="uq_worksheet_profiles_worksheet_id"),
    )

    op.create_table(
        "column_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("non_empty_count", sa.Integer(), nullable=False),
        sa.Column("empty_count", sa.Integer(), nullable=False),
        sa.Column("null_pct", sa.Float(), nullable=True),
        sa.Column("distinct_count", sa.Integer(), nullable=False),
        sa.Column("unique_pct", sa.Float(), nullable=True),
        sa.Column("duplicate_values", sa.Integer(), nullable=False),
        sa.Column("min_value", sa.Float(), nullable=True),
        sa.Column("max_value", sa.Float(), nullable=True),
        sa.Column("mean_value", sa.Float(), nullable=True),
        sa.Column("median_value", sa.Float(), nullable=True),
        sa.Column("sum_value", sa.Float(), nullable=True),
        sa.Column("earliest", sa.DateTime(), nullable=True),
        sa.Column("latest", sa.DateTime(), nullable=True),
        sa.Column("sample_values", sa.JSON(), nullable=False),
        sa.Column("additional_statistics", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_column_profiles"),
        sa.ForeignKeyConstraint(["column_id"], ["worksheet_columns.id"], name="fk_column_profiles_column_id", ondelete="CASCADE"),
        sa.UniqueConstraint("column_id", name="uq_column_profiles_column_id"),
    )


def downgrade() -> None:
    op.drop_table("column_profiles")
    op.drop_table("worksheet_profiles")
    op.drop_index("ix_worksheet_columns_worksheet_id", table_name="worksheet_columns")
    op.drop_table("worksheet_columns")
    op.drop_index("ix_worksheets_data_source_id", table_name="worksheets")
    op.drop_table("worksheets")
    with op.batch_alter_table("data_sources") as batch:
        batch.drop_constraint("ck_data_sources_status_valid", type_="check")
        batch.drop_column("processing_version")
        batch.drop_column("processing_error")
        batch.drop_column("processing_completed_at")
        batch.drop_column("processing_started_at")
        batch.create_check_constraint("ck_data_sources_status_valid", "status IN ('uploaded')")
