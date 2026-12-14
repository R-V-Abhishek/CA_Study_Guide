"""revision_sheets: sheet, sheet_block, sheet_cite; flags may target a sheet block (R1)

Not derived tables: `caf2 analyse` never touches them.

Revision ID: 0007_revision_sheets
Revises: 0006_exam_analysis
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_revision_sheets"
down_revision = "0006_exam_analysis"
branch_labels = None
depends_on = None

S = "castudy"
STATUSES = "'draft', 'checked', 'verified', 'published', 'withdrawn'"
KINDS = (
    "'terms', 'table', 'flow', 'formula', 'example', 'entries', 'key_idea', 'pitfall', "
    "'hook', 'memory_aid', 'printed'"
)


def upgrade() -> None:
    op.create_table(
        "sheet",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("concept_id", sa.BigInteger(), nullable=False),
        sa.Column("paper", sa.SmallInteger(), nullable=False),
        sa.Column("edition", sa.String(length=64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("format_version", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("drafted_by", sa.String(length=64), nullable=True),
        sa.Column("verified_by", sa.String(length=64), nullable=True),
        sa.Column("source_signature", sa.String(length=64), nullable=False),
        sa.Column(
            "checks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "omitted",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "sections",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "drafted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"status IN ({STATUSES})", name=op.f("ck_sheet_status_known")),
        sa.CheckConstraint("paper BETWEEN 1 AND 6", name=op.f("ck_sheet_paper_range")),
        sa.CheckConstraint(
            "edition ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'", name=op.f("ck_sheet_edition_format")
        ),
        sa.CheckConstraint(
            "source_signature ~ '^[0-9a-f]{64}$'", name=op.f("ck_sheet_signature_format")
        ),
        sa.CheckConstraint("format_version >= 1", name=op.f("ck_sheet_format_version_positive")),
        sa.CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name=op.f("ck_sheet_published_has_time"),
        ),
        sa.ForeignKeyConstraint(
            ["concept_id"],
            ["castudy.concept.id"],
            name=op.f("fk_sheet_concept_id_concept"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sheet")),
        sa.UniqueConstraint("concept_id", name=op.f("uq_sheet_concept_id")),
        schema=S,
    )
    op.create_table(
        "sheet_block",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("sheet_id", sa.BigInteger(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("section_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verify", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(f"kind IN ({KINDS})", name=op.f("ck_sheet_block_kind_known")),
        sa.CheckConstraint(
            "section_no >= 1 AND ordinal >= 1", name=op.f("ck_sheet_block_positions_positive")
        ),
        sa.ForeignKeyConstraint(
            ["sheet_id"],
            ["castudy.sheet.id"],
            name=op.f("fk_sheet_block_sheet_id_sheet"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sheet_block")),
        sa.UniqueConstraint("sheet_id", "ordinal", name=op.f("uq_sheet_block_sheet_id_ordinal")),
        schema=S,
    )
    op.create_table(
        "sheet_cite",
        sa.Column("block_id", sa.BigInteger(), nullable=False),
        sa.Column("document_id", sa.BigInteger(), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["castudy.sheet_block.id"],
            name=op.f("fk_sheet_cite_block_id_sheet_block"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["castudy.document.id"],
            name=op.f("fk_sheet_cite_document_id_document"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("block_id", "document_id", "page_no", name=op.f("pk_sheet_cite")),
        schema=S,
    )
    op.create_index(
        op.f("ix_sheet_cite_document_id"), "sheet_cite", ["document_id"], unique=False, schema=S
    )

    op.alter_column("flag", "item_id", existing_type=sa.BigInteger(), nullable=True, schema=S)
    op.add_column("flag", sa.Column("sheet_block_id", sa.BigInteger(), nullable=True), schema=S)
    op.create_foreign_key(
        op.f("fk_flag_sheet_block_id_sheet_block"),
        "flag",
        "sheet_block",
        ["sheet_block_id"],
        ["id"],
        source_schema=S,
        referent_schema=S,
        ondelete="CASCADE",
    )
    op.create_index(
        op.f("ix_flag_sheet_block_id"), "flag", ["sheet_block_id"], unique=False, schema=S
    )
    op.create_check_constraint(
        op.f("ck_flag_exactly_one_target"),
        "flag",
        "(item_id IS NULL) <> (sheet_block_id IS NULL)",
        schema=S,
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_flag_exactly_one_target"), "flag", schema=S, type_="check")
    op.execute(f"DELETE FROM {S}.flag WHERE sheet_block_id IS NOT NULL")
    op.drop_index(op.f("ix_flag_sheet_block_id"), table_name="flag", schema=S)
    op.drop_constraint(
        op.f("fk_flag_sheet_block_id_sheet_block"), "flag", schema=S, type_="foreignkey"
    )
    op.drop_column("flag", "sheet_block_id", schema=S)
    op.alter_column("flag", "item_id", existing_type=sa.BigInteger(), nullable=False, schema=S)
    op.drop_index(op.f("ix_sheet_cite_document_id"), table_name="sheet_cite", schema=S)
    op.drop_table("sheet_cite", schema=S)
    op.drop_table("sheet_block", schema=S)
    op.drop_table("sheet", schema=S)
