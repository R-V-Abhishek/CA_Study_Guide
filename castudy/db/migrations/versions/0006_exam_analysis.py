"""exam_analysis: exam slots, mark attribution, item links, examiner comments (A1)

Derived tables: `caf2 analyse` rebuilds them; owner data never lives here.

Revision ID: 0006_exam_analysis
Revises: 0005_study_api
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_exam_analysis"
down_revision = "0005_study_api"
branch_labels = None
depends_on = None

S = "castudy"


def upgrade() -> None:
    op.create_table(
        "exam_slot",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.BigInteger(), nullable=False),
        sa.Column("paper", sa.SmallInteger(), nullable=False),
        sa.Column("attempt", sa.String(length=16), nullable=False),
        sa.Column("number", sa.String(length=32), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("marks", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("choice_group", sa.Text(), nullable=True),
        sa.Column("or_group", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "attempt ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'", name=op.f("ck_exam_slot_attempt_format")
        ),
        sa.CheckConstraint(
            "kind IN ('mcq', 'case_scenario', 'descriptive')", name=op.f("ck_exam_slot_kind_known")
        ),
        sa.CheckConstraint(
            "marks IS NULL OR marks >= 0", name=op.f("ck_exam_slot_marks_nonnegative")
        ),
        sa.CheckConstraint("paper BETWEEN 1 AND 6", name=op.f("ck_exam_slot_paper_range")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["castudy.document.id"],
            name=op.f("fk_exam_slot_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["castudy.item.id"],
            name=op.f("fk_exam_slot_item_id_item"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_slot")),
        sa.UniqueConstraint("item_id", name=op.f("uq_exam_slot_item_id")),
        schema=S,
    )
    op.create_index(
        "ix_exam_slot_paper_attempt", "exam_slot", ["paper", "attempt"], unique=False, schema=S
    )
    op.create_table(
        "exam_mark",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("concept_id", sa.BigInteger(), nullable=True),
        sa.Column("chapter_id", sa.BigInteger(), nullable=True),
        sa.Column("marks", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("alt_set", sa.Text(), nullable=True),
        sa.Column("rule_version", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "marks IS NULL OR marks >= 0", name=op.f("ck_exam_mark_marks_nonnegative")
        ),
        sa.CheckConstraint("rule_version >= 1", name=op.f("ck_exam_mark_rule_version_positive")),
        sa.ForeignKeyConstraint(
            ["chapter_id"],
            ["castudy.concept.id"],
            name=op.f("fk_exam_mark_chapter_id_concept"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["concept_id"],
            ["castudy.concept.id"],
            name=op.f("fk_exam_mark_concept_id_concept"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["castudy.item.id"],
            name=op.f("fk_exam_mark_item_id_item"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["slot_id"],
            ["castudy.exam_slot.id"],
            name=op.f("fk_exam_mark_slot_id_exam_slot"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_mark")),
        sa.UniqueConstraint("item_id", name=op.f("uq_exam_mark_item_id")),
        schema=S,
    )
    op.create_index(
        op.f("ix_exam_mark_chapter_id"), "exam_mark", ["chapter_id"], unique=False, schema=S
    )
    op.create_index(op.f("ix_exam_mark_slot_id"), "exam_mark", ["slot_id"], unique=False, schema=S)

    op.create_table(
        "item_link",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("other_item_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("score", sa.REAL(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "kind IN ('asked_in_exam', 'repeat_of', 'similar')",
            name=op.f("ck_item_link_kind_known"),
        ),
        sa.CheckConstraint("item_id <> other_item_id", name=op.f("ck_item_link_not_self")),
        sa.CheckConstraint("score >= 0 AND score <= 1", name=op.f("ck_item_link_score_range")),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["castudy.item.id"],
            name=op.f("fk_item_link_item_id_item"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["other_item_id"],
            ["castudy.item.id"],
            name=op.f("fk_item_link_other_item_id_item"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("item_id", "other_item_id", name=op.f("pk_item_link")),
        schema=S,
    )
    op.create_index(
        op.f("ix_item_link_other_item_id"), "item_link", ["other_item_id"], unique=False, schema=S
    )
    op.create_table(
        "examiner_comment",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.BigInteger(), nullable=False),
        sa.Column("paper", sa.SmallInteger(), nullable=False),
        sa.Column("attempt", sa.String(length=16), nullable=False),
        sa.Column("number", sa.String(length=32), nullable=True),
        sa.Column("item_id", sa.BigInteger(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("topic_phrase", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "attempt ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'",
            name=op.f("ck_examiner_comment_attempt_format"),
        ),
        sa.CheckConstraint(
            "page_end >= page_start AND page_start >= 1", name=op.f("ck_examiner_comment_page_span")
        ),
        sa.CheckConstraint("paper BETWEEN 1 AND 6", name=op.f("ck_examiner_comment_paper_range")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["castudy.document.id"],
            name=op.f("fk_examiner_comment_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["castudy.item.id"],
            name=op.f("fk_examiner_comment_item_id_item"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_examiner_comment")),
        schema=S,
    )
    op.create_index(
        op.f("ix_examiner_comment_item_id"), "examiner_comment", ["item_id"], unique=False, schema=S
    )
    op.create_index(
        "ix_examiner_comment_paper_attempt",
        "examiner_comment",
        ["paper", "attempt"],
        unique=False,
        schema=S,
    )


def downgrade() -> None:
    op.drop_table("examiner_comment", schema=S)
    op.drop_table("item_link", schema=S)
    op.drop_table("exam_mark", schema=S)
    op.drop_table("exam_slot", schema=S)
