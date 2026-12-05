"""concepts: concept tree, tagging, citation rules and linked updates (B3)

Revision ID: 0004_concepts
Revises: 0003_extraction
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_concepts"
down_revision = "0003_extraction"
branch_labels = None
depends_on = None

S = "castudy"

CONCEPT_CHECKS = {
    "kind_known": "kind IN ('paper', 'module', 'chapter', 'unit', 'topic')",
    "source_known": "source IN ('part', 'contents', 'heading', 'syllabus', 'manual')",
    "weightage_range": "weightage_low IS NULL OR weightage_high >= weightage_low",
}
ITEM_CHECKS = {
    "tag_status_known": "tag_status IS NULL OR tag_status IN ('tagged', 'leftover')",
    "leftover_note": "tag_status IS DISTINCT FROM 'leftover' OR tag_note IS NOT NULL",
}
RULE_CHECKS = {
    "kind_known": "kind IN ('defining', 'dominant', 'ambiguous')",
    "ambiguous_open": "(kind = 'ambiguous') = (concept_id IS NULL)",
}
LINK_CHECKS = {
    "kind_known": "kind IN ('corrigendum', 'statutory_update', 'judicial_update')",
}


def _checks(table: str, checks: dict[str, str]) -> None:
    for name, condition in checks.items():
        op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, condition, schema=S)


def _drop_checks(table: str, checks: dict[str, str]) -> None:
    for name in checks:
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check", schema=S)


def upgrade() -> None:
    # concept (empty before B3, so NOT NULL columns need no default)
    op.add_column("concept", sa.Column("kind", sa.String(16), nullable=False), schema=S)
    op.add_column("concept", sa.Column("source", sa.String(16), nullable=False), schema=S)
    op.add_column("concept", sa.Column("weightage_section", sa.String(16), nullable=True), schema=S)
    op.add_column("concept", sa.Column("weightage_low", sa.Numeric(5, 2), nullable=True), schema=S)
    op.add_column("concept", sa.Column("weightage_high", sa.Numeric(5, 2), nullable=True), schema=S)
    op.add_column(
        "concept",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema=S,
    )
    _checks("concept", CONCEPT_CHECKS)

    # item: tagging outcome
    op.add_column("item", sa.Column("tag_signature", sa.String(64), nullable=True), schema=S)
    op.add_column("item", sa.Column("tag_status", sa.String(16), nullable=True), schema=S)
    op.add_column("item", sa.Column("tag_note", sa.Text(), nullable=True), schema=S)
    _checks("item", ITEM_CHECKS)

    # item_concept
    op.add_column(
        "item_concept",
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema=S,
    )
    op.add_column(
        "item_concept",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        schema=S,
    )
    op.add_column(
        "item_concept", sa.Column("tagger_version", sa.String(32), nullable=True), schema=S
    )
    op.create_index(
        "uq_item_concept_one_primary",
        "item_concept",
        ["item_id"],
        unique=True,
        schema=S,
        postgresql_where=sa.text("is_primary"),
    )

    # citation_rule
    op.alter_column("citation_rule", "concept_id", nullable=True, schema=S)
    op.add_column("citation_rule", sa.Column("kind", sa.String(16), nullable=False), schema=S)
    op.add_column("citation_rule", sa.Column("paper", sa.SmallInteger(), nullable=True), schema=S)
    op.add_column(
        "citation_rule",
        sa.Column(
            "candidates",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        schema=S,
    )
    op.add_column(
        "citation_rule",
        sa.Column("mentions", sa.Integer(), server_default=sa.text("0"), nullable=False),
        schema=S,
    )
    _checks("citation_rule", RULE_CHECKS)

    # corrigendum: also statutory/judicial updates
    op.add_column(
        "corrigendum",
        sa.Column("kind", sa.String(32), server_default="corrigendum", nullable=False),
        schema=S,
    )
    op.add_column("corrigendum", sa.Column("item_id", sa.BigInteger(), nullable=True), schema=S)
    op.create_foreign_key(
        op.f("fk_corrigendum_item_id_item"),
        "corrigendum",
        "item",
        ["item_id"],
        ["id"],
        source_schema=S,
        referent_schema=S,
        ondelete="CASCADE",
    )
    _checks("corrigendum", LINK_CHECKS)


def downgrade() -> None:
    _drop_checks("corrigendum", LINK_CHECKS)
    op.drop_constraint(
        op.f("fk_corrigendum_item_id_item"), "corrigendum", type_="foreignkey", schema=S
    )
    op.drop_column("corrigendum", "item_id", schema=S)
    op.drop_column("corrigendum", "kind", schema=S)

    _drop_checks("citation_rule", RULE_CHECKS)
    for column in ("mentions", "candidates", "paper", "kind"):
        op.drop_column("citation_rule", column, schema=S)
    op.execute(f"DELETE FROM {S}.citation_rule WHERE concept_id IS NULL")
    op.alter_column("citation_rule", "concept_id", nullable=False, schema=S)

    op.drop_index("uq_item_concept_one_primary", table_name="item_concept", schema=S)
    for column in ("tagger_version", "evidence", "is_primary"):
        op.drop_column("item_concept", column, schema=S)

    _drop_checks("item", ITEM_CHECKS)
    for column in ("tag_note", "tag_status", "tag_signature"):
        op.drop_column("item", column, schema=S)

    _drop_checks("concept", CONCEPT_CHECKS)
    for column in (
        "updated_at",
        "weightage_high",
        "weightage_low",
        "weightage_section",
        "source",
        "kind",
    ):
        op.drop_column("concept", column, schema=S)
