#!/usr/bin/env python3
"""Export one v1 user's study data to JSON (format "castudy-v1-export/1", docs/api/v1-export.md).

Standalone: Python 3.11+ and psycopg only. All reads run in ONE transaction set READ ONLY, so
the script cannot change v1. The file holds personal data: it is written with mode 0600.
Use `--out -` to write to stdout (for `docker compose run` pipelines).
"""

import argparse
import json
import os
import socket
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

FORMAT = "castudy-v1-export/1"

# table -> (SQL, parameters use %(uid)s). Column names are v1's real ones.
USER_TABLES: dict[str, str] = {
    "progress": (
        "SELECT node_id, status, status_changed_at, first_done_at, last_revised_at, verify_flag"
        " FROM app.progress WHERE user_id = %(uid)s ORDER BY node_id"
    ),
    "progress_events": (
        "SELECT id, node_id, from_status, to_status, at FROM app.progress_event"
        " WHERE user_id = %(uid)s ORDER BY id"
    ),
    "notes": (
        "SELECT node_id, body, updated_at FROM app.note WHERE user_id = %(uid)s ORDER BY node_id"
    ),
    "revision_events": (
        "SELECT id, node_id, outcome, at FROM app.revision_event"
        " WHERE user_id = %(uid)s ORDER BY id"
    ),
    "mock_tests": (
        "SELECT id, paper_id, attempt_id, label, score, max_score, taken_on, notes"
        " FROM app.mock_test WHERE user_id = %(uid)s ORDER BY id"
    ),
    "study_sessions": (
        "SELECT id, node_id, started_at, ended_at, minutes FROM app.study_session"
        " WHERE user_id = %(uid)s ORDER BY id"
    ),
}
SHARED_TABLES: dict[str, str] = {
    "papers": "SELECT id, code, name FROM ref.paper ORDER BY id",
    "nodes": (
        "SELECT id, paper_id, parent_id, level, name, seq, status FROM ref.node"
        " ORDER BY paper_id, seq, id"
    ),
}
SETTINGS_SQL = (
    "SELECT target_attempt_id, selected_paper_ids, exam_start_date, hours_per_week,"
    " minutes_per_subtopic, revision_intervals FROM app.settings WHERE user_id = %(uid)s"
)


def _json(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"cannot serialise {type(value).__name__}")


def _plain_url(url: str) -> str:
    """Accept SQLAlchemy-style URLs (postgresql+psycopg://...)."""
    scheme, sep, rest = url.partition("://")
    return scheme.split("+", 1)[0] + sep + rest


def build_export(conn: psycopg.Connection[dict[str, Any]], user_id: int | None) -> dict[str, Any]:
    """Read everything inside the caller's READ ONLY transaction."""
    conn.execute("SET TRANSACTION READ ONLY")
    users = conn.execute(
        "SELECT id, name, email, issuer, subject FROM app.user_account"
        " WHERE status = 'active' ORDER BY id"
    ).fetchall()
    if user_id is None:
        if len(users) != 1:
            ids = ", ".join(str(u["id"]) for u in users)
            raise SystemExit(f"{len(users)} active users ({ids}); choose one with --user-id")
        user = users[0]
    else:
        found = conn.execute(
            "SELECT id, name, email, issuer, subject FROM app.user_account WHERE id = %s",
            (user_id,),
        ).fetchone()
        if found is None:
            raise SystemExit(f"no user with id {user_id}")
        user = found
    params = {"uid": user["id"]}
    settings = conn.execute(SETTINGS_SQL, params).fetchone()
    if settings is not None:
        settings = {
            "target_attempt_id": settings["target_attempt_id"],
            "selected_paper_ids": settings["selected_paper_ids"],
            "exam_start_date": settings["exam_start_date"],
            "hours_per_week": settings["hours_per_week"],
            "minutes_per_subtopic": settings["minutes_per_subtopic"],
            "revision_intervals": settings["revision_intervals"],
        }
    tables = {name: conn.execute(sql, params).fetchall() for name, sql in USER_TABLES.items()}
    tables |= {name: conn.execute(sql).fetchall() for name, sql in SHARED_TABLES.items()}
    revision = conn.execute("SELECT version_num FROM ops.alembic_version").fetchone()
    return {
        "format": FORMAT,
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": {
            "alembic_revision": revision["version_num"] if revision else None,
            "host": socket.gethostname(),
        },
        "user": dict(user),
        "settings": settings,
        **tables,
        "counts": {name: len(rows) for name, rows in tables.items()},
    }


def export(database_url: str, user_id: int | None) -> dict[str, Any]:
    with psycopg.connect(_plain_url(database_url), row_factory=dict_row) as conn:
        try:
            return build_export(conn, user_id)
        finally:
            conn.rollback()  # nothing to commit; the transaction only reads


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--out", required=True, help="output file, or - for stdout")
    parser.add_argument("--user-id", type=int, help="default: the only active user")
    args = parser.parse_args(argv)
    if not args.database_url:
        parser.error("--database-url or DATABASE_URL is required")
    text = json.dumps(export(args.database_url, args.user_id), default=_json, indent=1)
    if args.out == "-":
        sys.stdout.write(text + "\n")
        return
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    os.chmod(args.out, 0o600)
    print(f"wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
