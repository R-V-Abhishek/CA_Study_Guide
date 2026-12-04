"""extraction: document_page and document extraction outcome

Revision ID: 0003_extraction
Revises: 0002_acquisition
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_extraction"
down_revision = "0002_acquisition"
branch_labels = None
depends_on = None

DOCUMENT_CHECKS = {
    "extract_status_known": "extract_status IS NULL OR extract_status IN ('ok', 'attention', 'excluded', 'failed')",
    "extract_note_required": "extract_status NOT IN ('excluded', 'failed') OR extract_note IS NOT NULL",
}


def upgrade() -> None:
    op.create_table(
        "document_page",
        sa.Column("document_id", sa.BigInteger(), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("chars", sa.Integer(), nullable=False),
        sa.Column("ocr_confidence", sa.REAL(), nullable=True),
        sa.Column("has_table", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("page_no >= 1", name=op.f("ck_document_page_page_positive")),
        sa.CheckConstraint(
            "source IN ('native', 'ocr')", name=op.f("ck_document_page_source_known")
        ),
        sa.CheckConstraint(
            "ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1)",
            name=op.f("ck_document_page_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["castudy.document.id"],
            name=op.f("fk_document_page_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("document_id", "page_no", name=op.f("pk_document_page")),
        schema="castudy",
    )
    op.add_column(
        "document", sa.Column("extractor", sa.String(length=64), nullable=True), schema="castudy"
    )
    op.add_column(
        "document",
        sa.Column("extractor_version", sa.String(length=32), nullable=True),
        schema="castudy",
    )
    op.add_column(
        "document",
        sa.Column("extract_signature", sa.String(length=64), nullable=True),
        schema="castudy",
    )
    op.add_column(
        "document",
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True),
        schema="castudy",
    )
    op.add_column(
        "document",
        sa.Column("extract_status", sa.String(length=16), nullable=True),
        schema="castudy",
    )
    op.add_column("document", sa.Column("extract_note", sa.Text(), nullable=True), schema="castudy")
    for name, condition in DOCUMENT_CHECKS.items():
        op.create_check_constraint(
            op.f(f"ck_document_{name}"), "document", condition, schema="castudy"
        )


def downgrade() -> None:
    for name in DOCUMENT_CHECKS:
        op.drop_constraint(op.f(f"ck_document_{name}"), "document", type_="check", schema="castudy")
    op.drop_column("document", "extract_note", schema="castudy")
    op.drop_column("document", "extract_status", schema="castudy")
    op.drop_column("document", "extracted_at", schema="castudy")
    op.drop_column("document", "extract_signature", schema="castudy")
    op.drop_column("document", "extractor_version", schema="castudy")
    op.drop_column("document", "extractor", schema="castudy")
    op.drop_table("document_page", schema="castudy")
