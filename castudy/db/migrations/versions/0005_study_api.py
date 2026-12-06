"""study_api: search, item citations, settings, plan rollover, auth, mocks, v1 import (B4)

Revision ID: 0005_study_api
Revises: 0004_concepts
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_study_api"
down_revision = "0004_concepts"
branch_labels = None
depends_on = None

S = "castudy"

ITEM_SEARCH = (
    "setweight(to_tsvector('english'::regconfig, question_text), 'A')"
    " || setweight(to_tsvector('english'::regconfig, coalesce(answer_text, '')), 'B')"
)


def _jsonb(name: str, default: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        server_default=sa.text(f"'{default}'::jsonb"),
        nullable=False,
    )


def upgrade() -> None:
    # document: mock blueprint
    op.add_column("document", sa.Column("max_marks", sa.Numeric(6, 2), nullable=True), schema=S)
    op.add_column("document", _jsonb("choices", "[]"), schema=S)

    # item: full-text search
    op.add_column(
        "item",
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(ITEM_SEARCH, persisted=True),
            nullable=True,
        ),
        schema=S,
    )
    op.create_index(
        "ix_item_search", "item", ["search"], unique=False, schema=S, postgresql_using="gin"
    )
    op.create_table(
        "item_citation",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            [f"{S}.item.id"],
            name=op.f("fk_item_citation_item_id_item"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("item_id", "key", name=op.f("pk_item_citation")),
        schema=S,
    )
    op.create_index(op.f("ix_item_citation_key"), "item_citation", ["key"], schema=S)

    # account
    op.add_column("account", sa.Column("email", sa.Text(), nullable=True), schema=S)
    op.add_column("account", _jsonb("settings", "{}"), schema=S)

    # auth (ported from v1)
    op.create_table(
        "auth_session",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("csrf_token", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            [f"{S}.account.id"],
            name=op.f("fk_auth_session_account_id_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_auth_session")),
        schema=S,
    )
    op.create_index(op.f("ix_auth_session_account_id"), "auth_session", ["account_id"], schema=S)
    op.create_table(
        "login_transaction",
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("nonce", sa.Text(), nullable=False),
        sa.Column("code_verifier", sa.Text(), nullable=False),
        sa.Column("return_to", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("state_hash", name=op.f("pk_login_transaction")),
        schema=S,
    )

    # plan_entry (empty before B4, so NOT NULL needs no default)
    op.add_column("plan_entry", sa.Column("planned_day", sa.Date(), nullable=False), schema=S)
    op.add_column(
        "plan_entry", sa.Column("rolled_at", sa.DateTime(timezone=True), nullable=True), schema=S
    )

    # mocks
    op.add_column("mock_session", _jsonb("composition", "{}"), schema=S)
    op.add_column("mock_session", sa.Column("max_marks", sa.Numeric(6, 2), nullable=True), schema=S)
    op.add_column("mock_session", sa.Column("score", sa.Numeric(6, 2), nullable=True), schema=S)
    op.create_index(
        "uq_attempt_mock_item",
        "attempt",
        ["mock_session_id", "item_id"],
        unique=True,
        schema=S,
        postgresql_where=sa.text("mock_session_id IS NOT NULL"),
    )

    # v1 import ledger
    op.create_table(
        "import_record",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("v1_kind", sa.String(32), nullable=False),
        sa.Column("v1_key", sa.Text(), nullable=False),
        sa.Column("v1_node_id", sa.Text(), nullable=True),
        sa.Column("mapping", sa.String(16), nullable=False),
        sa.Column("concept_id", sa.BigInteger(), nullable=True),
        sa.Column("target_table", sa.String(32), nullable=True),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "imported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mapping IN ('path', 'title', 'parent', 'unmapped')",
            name=op.f("ck_import_record_mapping_known"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            [f"{S}.account.id"],
            name=op.f("fk_import_record_account_id_account"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["concept_id"],
            [f"{S}.concept.id"],
            name=op.f("fk_import_record_concept_id_concept"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_record")),
        sa.UniqueConstraint(
            "account_id",
            "v1_kind",
            "v1_key",
            name=op.f("uq_import_record_account_id_v1_kind_v1_key"),
        ),
        schema=S,
    )


def downgrade() -> None:
    op.drop_table("import_record", schema=S)
    op.drop_index("uq_attempt_mock_item", table_name="attempt", schema=S)
    for column in ("score", "max_marks", "composition"):
        op.drop_column("mock_session", column, schema=S)
    for column in ("rolled_at", "planned_day"):
        op.drop_column("plan_entry", column, schema=S)
    op.drop_table("login_transaction", schema=S)
    op.drop_index(op.f("ix_auth_session_account_id"), table_name="auth_session", schema=S)
    op.drop_table("auth_session", schema=S)
    for column in ("settings", "email"):
        op.drop_column("account", column, schema=S)
    op.drop_index(op.f("ix_item_citation_key"), table_name="item_citation", schema=S)
    op.drop_table("item_citation", schema=S)
    op.drop_index("ix_item_search", table_name="item", schema=S)
    op.drop_column("item", "search", schema=S)
    for column in ("choices", "max_marks"):
        op.drop_column("document", column, schema=S)
