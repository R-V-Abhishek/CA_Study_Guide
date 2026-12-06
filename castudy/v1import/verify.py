"""Item-by-item verification of an import against its export, and the audit sample (B4 lane C)."""

import json
import random
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.db.models import Account, ImportRecord, MockSession, Note, StudyLog
from castudy.v1import.importer import CHECKED, ist_day
from castudy.v1import.models import V1Export

KINDS = {
    "progress": "progress",
    "progress_events": "progress_event",
    "notes": "note",
    "revision_events": "revision_event",
    "mock_tests": "mock_test",
    "study_sessions": "study_session",
}


def _key(table: str, row: Any) -> str:
    return row.node_id if table in ("progress", "notes") else str(row.id)


def verify(session: Session, export: V1Export, subject: str | None = None) -> list[str]:
    """Mismatches between the export and the database; an empty list means all agree."""
    account = session.scalar(
        select(Account).where(Account.auth_subject == (subject or export.user.subject))
    )
    if account is None:
        return ["no v2 account for the export user"]
    records = {
        (r.v1_kind, r.v1_key): r
        for r in session.scalars(select(ImportRecord).where(ImportRecord.account_id == account.id))
    }
    names = {n.id: n.name for n in export.nodes}
    bad: list[str] = []
    for table in CHECKED:
        for row in getattr(export, table):
            if (KINDS[table], _key(table, row)) not in records:
                bad.append(f"{table} {_key(table, row)}: no import_record")
    for n in export.notes:
        rec = records.get(("note", n.node_id))
        if rec is None or rec.target_table is None:
            if rec is not None and rec.target_table is None and rec.note != "no concept":
                bad.append(f"note {n.node_id}: skipped without a reason")
            continue
        note = session.get(Note, rec.target_id)
        if note is None or note.account_id != account.id:
            bad.append(f"note {n.node_id}: v2 note {rec.target_id} missing")
            continue
        exact = rec.mapping in ("path", "title")
        expected = (
            n.body
            if exact
            else f"Imported from v1 node: {names.get(n.node_id, n.node_id)}\n{n.body}"
        )
        if note.body != expected:
            bad.append(f"note {n.node_id}: body differs")
        if note.body[-len(n.body) :] != n.body:
            bad.append(f"note {n.node_id}: original text not kept verbatim")
        if note.concept_id != rec.concept_id:
            bad.append(f"note {n.node_id}: concept differs from import_record")
    for p in export.progress:
        if p.status != "done":
            continue
        rec = records.get(("progress", p.node_id))
        if rec is None:
            continue
        if rec.target_table is None:
            if not (rec.note or "").startswith(("partial", "unmapped")):
                bad.append(f"progress {p.node_id}: done mark skipped without a reason")
            continue
        log = session.get(StudyLog, rec.target_id)
        mark_day = ist_day(p.first_done_at or p.status_changed_at)
        if log is None or log.account_id != account.id:
            bad.append(f"progress {p.node_id}: study_log {rec.target_id} missing")
        elif log.pass_no != 1 or log.concept_id != rec.concept_id:
            bad.append(f"progress {p.node_id}: study_log row is not pass 1 of the mapped concept")
        elif log.day < mark_day:
            bad.append(f"progress {p.node_id}: logged day {log.day} is before the done day")
    for t in export.mock_tests:
        rec = records.get(("mock_test", str(t.id)))
        row = session.get(MockSession, rec.target_id) if rec and rec.target_id else None
        if rec is not None and (
            row is None or row.score != Decimal(t.score) or row.max_marks != Decimal(t.max_score)
        ):
            bad.append(f"mock_test {t.id}: score differs")
    return bad


def audit_sample(
    session: Session,
    export: V1Export,
    out: Path,
    *,
    fraction: float = 0.1,
    seed: int = 20261206,
    subject: str | None = None,
) -> int:
    """Write a seeded random sample of imported rows as export/v2 row pairs; returns its size."""
    account = session.scalar(
        select(Account).where(Account.auth_subject == (subject or export.user.subject))
    )
    if account is None:
        raise ValueError("no v2 account for the export user")
    rows = {(KINDS[t], _key(t, r)): (t, r) for t in CHECKED for r in getattr(export, t)}
    records = sorted(
        (
            r
            for r in session.scalars(
                select(ImportRecord).where(
                    ImportRecord.account_id == account.id, ImportRecord.target_table.is_not(None)
                )
            )
        ),
        key=lambda r: r.id,
    )
    picked = random.Random(seed).sample(records, max(1, round(len(records) * fraction)))
    models = {"study_log": StudyLog, "note": Note, "mock_session": MockSession}
    pairs = []
    for rec in sorted(picked, key=lambda r: r.id):
        table, row = rows[(rec.v1_kind, rec.v1_key)]
        target = session.get(models[rec.target_table or ""], rec.target_id)
        pairs.append(
            {
                "export_table": table,
                "export_row": row.model_dump(mode="json"),
                "import_record": {"mapping": rec.mapping, "note": rec.note},
                "v2_table": rec.target_table,
                "v2_row": {c.name: getattr(target, c.name) for c in target.__table__.columns}
                if target
                else None,
            }
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pairs, indent=1, default=_plain), encoding="utf-8")
    return len(pairs)


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else str(value)
