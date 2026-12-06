"""Import a v1 export into v2 (B4 lane C). One transaction; idempotent via `import_record`.

Rules (docs/api/v1-export.md):
- A v2 concept is logged (pass 1) only when it has a path/title-mapped v1 node and every v1 node
  mapped to it, with every leaf beneath those, is done. A concept reached only through `parent`
  mappings is reported as partial, never marked. Logging a concept also cascades to its v2
  descendants that v1 does not contradict (a done v1 chapter is a done v2 chapter).
- Revisions become passes 2-4: the k-th revision of every leaf under a concept, latest day
  (clamped so a pass is never dated before the previous one).
- Notes land on the mapped concept, else the nearest mapped ancestor, else the paper's root.
"""

import json
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.api.schemas import StudySettings
from castudy.concepts.models import EDITION
from castudy.db.models import Account, Concept, ImportRecord, MockSession, Note, StudyLog
from castudy.v1import.mapper import ConceptRef, Mapping, map_nodes
from castudy.v1import.models import V1Export, V1Node

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_REPORT = Path("data/v1/import-report.json")
CHECKED = (
    "progress",
    "progress_events",
    "notes",
    "revision_events",
    "mock_tests",
    "study_sessions",
)
MAX_PASS = 4


class ImportCheckError(RuntimeError):
    """exported != imported + skipped + already for some table."""


@dataclass
class TableStats:
    exported: int = 0
    imported: int = 0
    already: int = 0
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1

    @property
    def balanced(self) -> bool:
        return self.exported == self.imported + self.already + sum(self.skipped.values())


@dataclass
class ImportSummary:
    report: dict[str, Any]
    new_rows: int
    dry_run: bool


def ist_day(moment: datetime) -> date:
    return moment.astimezone(IST).date()


class _V1Tree:
    def __init__(self, export: V1Export) -> None:
        self.nodes = {n.id: n for n in export.nodes}
        self.children: dict[str, list[str]] = {}
        for node in export.nodes:
            if node.parent_id:
                self.children.setdefault(node.parent_id, []).append(node.id)
        self.done = {p.node_id: p for p in export.progress if p.status == "done"}
        self.events: dict[str, list[tuple[datetime, int]]] = {}
        for event in export.revision_events:
            self.events.setdefault(event.node_id, []).append((event.at, event.id))
        for events in self.events.values():
            events.sort()
        self._complete: dict[str, date | None] = {}

    def done_day(self, node_id: str) -> date | None:
        """Latest day of the done leaves under the node, or None if any leaf is not done."""
        if node_id in self._complete:
            return self._complete[node_id]
        kids = self.children.get(node_id, [])
        result: date | None
        if not kids:
            row = self.done.get(node_id)
            result = ist_day(row.first_done_at or row.status_changed_at) if row else None
        else:
            days = [self.done_day(k) for k in kids]
            result = None if any(d is None for d in days) else max(d for d in days if d)
        self._complete[node_id] = result
        return result

    def revision(self, node_id: str, k: int) -> tuple[date, list[int]] | None:
        """The k-th revision day (1-based) of the node and the event ids behind it."""
        own = self.events.get(node_id, [])
        if len(own) >= k:
            at, event_id = own[k - 1]
            return ist_day(at), [event_id]
        kids = self.children.get(node_id, [])
        if not kids:
            return None
        found = [self.revision(kid, k) for kid in kids]
        if any(f is None for f in found):
            return None
        parts = [f for f in found if f]
        return max(d for d, _ in parts), [i for _, ids in parts for i in ids]


def _account(session: Session, export: V1Export, subject: str | None) -> Account:
    key = subject or export.user.subject
    if not key:
        raise ValueError("the export user has no subject; pass --subject")
    account = session.scalar(select(Account).where(Account.auth_subject == key))
    if account is None:
        account = Account(auth_subject=key, display_name=export.user.name, email=export.user.email)
        session.add(account)
        session.flush()
    return account


def _paper_number(paper_id: str, codes: dict[str, str]) -> int | None:
    code = codes.get(paper_id, paper_id.rsplit(".", 1)[-1])
    return int(code[1]) if len(code) == 2 and code[0] == "P" and code[1].isdigit() else None


def import_v1(
    session: Session,
    export: V1Export,
    *,
    subject: str | None = None,
    dry_run: bool = False,
    report_path: Path | None = DEFAULT_REPORT,
    edition: str = EDITION,
) -> ImportSummary:
    """Import in the caller's session; commits (or rolls back for a dry run) at the end."""
    try:
        report, new_rows = _run(session, export, subject, dry_run, edition)
    except BaseException:
        session.rollback()
        raise
    if dry_run:
        session.rollback()
    else:
        session.commit()
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    if not report["check"]["ok"]:
        raise ImportCheckError(f"count check failed: {report['check']['failed']}")
    return ImportSummary(report, new_rows, dry_run)


def _run(
    session: Session, export: V1Export, subject: str | None, dry_run: bool, edition: str
) -> tuple[dict[str, Any], int]:
    account = _account(session, export, subject)
    tree = _V1Tree(export)
    codes = {p.id: p.code for p in export.papers}
    concepts = [
        ConceptRef(c.id, c.path, c.title, c.kind, c.paper)
        for c in session.scalars(select(Concept).where(Concept.edition == edition))
    ]
    by_id = {c.id: c for c in concepts}
    v2_children: dict[int, list[int]] = {}
    for parent_id, child_id in session.execute(
        select(Concept.parent_id, Concept.id).where(
            Concept.edition == edition, Concept.parent_id.is_not(None)
        )
    ):
        if parent_id is not None:
            v2_children.setdefault(parent_id, []).append(child_id)
    mapping = map_nodes(export.nodes, codes, concepts)
    already = {
        (r.v1_kind, r.v1_key)
        for r in session.scalars(select(ImportRecord).where(ImportRecord.account_id == account.id))
    }
    stats = {name: TableStats(len(getattr(export, name))) for name in CHECKED}
    unmapped: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    records: list[ImportRecord] = []

    def record(
        kind: str,
        key: str,
        node_id: str | None,
        mapped: Mapping | None,
        *,
        target: tuple[str, int] | None = None,
        concept_id: int | None = None,
        note: str | None = None,
    ) -> None:
        records.append(
            ImportRecord(
                account_id=account.id,
                v1_kind=kind,
                v1_key=key,
                v1_node_id=node_id,
                mapping=mapped.kind if mapped else "path",
                concept_id=concept_id,
                target_table=target[0] if target else None,
                target_id=target[1] if target else None,
                note=note,
            )
        )

    def settle(table: str, kind: str, key: str) -> bool:
        """True when the row is new; counts and returns False for one already imported."""
        if (kind, key) in already:
            stats[table].already += 1
            return False
        return True

    def node_info(node_id: str | None) -> tuple[Mapping | None, V1Node | None]:
        return (mapping.get(node_id) if node_id else None), (
            tree.nodes.get(node_id) if node_id else None
        )

    def report_unmapped(table: str, key: str, node_id: str | None) -> None:
        node = tree.nodes.get(node_id) if node_id else None
        unmapped.append(
            {
                "table": table,
                "key": key,
                "node_id": node_id,
                "node": node.name if node else None,
                "paper": codes.get(node.paper_id) if node else None,
            }
        )

    # ---- which concepts are complete in v1, and their pass days
    members: dict[int, list[str]] = {}
    for node_id, hit in mapping.items():
        if hit.kind != "unmapped" and hit.concept_id is not None:
            members.setdefault(hit.concept_id, []).append(node_id)
    eligible: dict[int, date] = {}
    for concept_id, node_ids in members.items():
        if not any(mapping[n].kind in ("path", "title") for n in node_ids):
            continue
        member_days = [tree.done_day(n) for n in node_ids]
        if all(d is not None for d in member_days):
            eligible[concept_id] = max(d for d in member_days if d)

    def contradicted(concept_id: int) -> bool:
        return any(tree.done_day(n) is None for n in members.get(concept_id, []))

    plan: dict[tuple[int, int], tuple[date, int | None]] = {}  # (concept, pass) -> day, root
    revision_use: dict[int, list[tuple[int, int]]] = {}  # event id -> (concept, pass)
    for concept_id, day in eligible.items():
        days = {1: day}
        for k in range(1, MAX_PASS):
            found = [tree.revision(n, k) for n in members[concept_id]]
            if any(f is None for f in found):
                break
            parts = [f for f in found if f]
            days[k + 1] = max(days[k], max(d for d, _ in parts))
            for _, ids in parts:
                for event_id in ids:
                    revision_use.setdefault(event_id, []).append((concept_id, k + 1))
        for pass_no, pass_day in days.items():
            plan[(concept_id, pass_no)] = (pass_day, None)
    for concept_id in list(eligible):
        stack = list(v2_children.get(concept_id, []))
        while stack:
            child = stack.pop()
            stack.extend(v2_children.get(child, []))
            if child in eligible or contradicted(child):
                continue
            for pass_no in range(1, MAX_PASS + 1):
                if (concept_id, pass_no) in plan and (child, pass_no) not in plan:
                    plan[(child, pass_no)] = (plan[(concept_id, pass_no)][0], concept_id)
    existing = {
        (r.concept_id, r.pass_no): r.id
        for r in session.scalars(select(StudyLog).where(StudyLog.account_id == account.id))
    }
    log_id: dict[tuple[int, int], int] = dict(existing)
    new_logs = 0
    for (concept_id, pass_no), (day, root) in sorted(plan.items(), key=lambda kv: kv[0]):
        if (concept_id, pass_no) in existing:
            continue
        # a cascade row is only written when its direct root row exists or is new
        row = StudyLog(
            account_id=account.id,
            concept_id=concept_id,
            pass_no=pass_no,
            day=day,
            via="direct" if root is None else "cascade",
            cascade_root_id=root,
        )
        session.add(row)
        session.flush()
        log_id[(concept_id, pass_no)] = row.id
        new_logs += 1

    # ---- progress
    for p in export.progress:
        key = p.node_id
        if not settle("progress", "progress", key):
            continue
        m, node = node_info(p.node_id)
        st = stats["progress"]
        if m is None or m.kind == "unmapped":
            st.skip("unmapped node")
            report_unmapped("progress", key, p.node_id)
            record("progress", key, p.node_id, m or Mapping("unmapped", None), note="unmapped")
        elif p.status != "done":
            st.skip(f"{p.status} (reported only)")
            record("progress", key, p.node_id, m, concept_id=m.concept_id, note=p.status)
        elif m.concept_id in eligible:
            st.imported += 1
            record(
                "progress",
                key,
                p.node_id,
                m,
                concept_id=m.concept_id,
                target=("study_log", log_id[(m.concept_id, 1)]),
            )
        else:
            st.skip("partial: concept not fully done in v1")
            concept = by_id[m.concept_id] if m.concept_id else None
            partial.append(
                {
                    "table": "progress",
                    "node_id": p.node_id,
                    "node": node.name if node else None,
                    "paper": codes.get(node.paper_id) if node else None,
                    "mapping": m.kind,
                    "concept": concept.path if concept else None,
                }
            )
            record("progress", key, p.node_id, m, concept_id=m.concept_id, note="partial")

    # ---- revision events
    for event in export.revision_events:
        key = str(event.id)
        if not settle("revision_events", "revision_event", key):
            continue
        m, _ = node_info(event.node_id)
        st = stats["revision_events"]
        used = revision_use.get(event.id)
        if used:
            concept_id, pass_no = used[0]
            st.imported += 1
            record(
                "revision_event",
                key,
                event.node_id,
                m,
                concept_id=concept_id,
                target=("study_log", log_id[(concept_id, pass_no)]),
            )
            continue
        if m is None or m.kind == "unmapped":
            reason = "unmapped node"
            report_unmapped("revision_events", key, event.node_id)
        elif m.concept_id not in eligible:
            reason = "concept not logged (partial or unmapped)"
        else:
            reason = "beyond pass 4 or not matched by every leaf"
        st.skip(reason)
        record(
            "revision_event",
            key,
            event.node_id,
            m or Mapping("unmapped", None),
            concept_id=m.concept_id if m else None,
            note=reason,
        )

    # ---- notes
    for n in export.notes:
        key = n.node_id
        if not settle("notes", "note", key):
            continue
        m, node = node_info(n.node_id)
        st = stats["notes"]
        if m is None or m.concept_id is None:
            st.skip("no v2 concept for the node")
            report_unmapped("notes", key, n.node_id)
            record("note", key, n.node_id, m or Mapping("unmapped", None), note="no concept")
            continue
        body = n.body
        if m.kind not in ("path", "title"):
            body = f"Imported from v1 node: {node.name if node else n.node_id}\n{n.body}"
            report_unmapped("notes", key, n.node_id)
        note_row = Note(
            account_id=account.id,
            concept_id=m.concept_id,
            body=body,
            created_at=n.updated_at,
            updated_at=n.updated_at,
        )
        session.add(note_row)
        session.flush()
        st.imported += 1
        record("note", key, n.node_id, m, concept_id=m.concept_id, target=("note", note_row.id))

    # ---- mock tests
    for t in export.mock_tests:
        key = str(t.id)
        if not settle("mock_tests", "mock_test", key):
            continue
        moment = datetime.combine(t.taken_on, time(0), tzinfo=IST)
        row_ = MockSession(
            account_id=account.id,
            document_id=None,
            started_at=moment,
            finished_at=moment,
            max_marks=Decimal(t.max_score),
            score=Decimal(t.score),
            composition={
                "v1": {
                    "label": t.label,
                    "paper": codes.get(t.paper_id, t.paper_id),
                    "attempt": t.attempt_id,
                    "notes": t.notes,
                }
            },
        )
        session.add(row_)
        session.flush()
        stats["mock_tests"].imported += 1
        record("mock_test", key, None, None, target=("mock_session", row_.id), note="no node")

    # ---- reported only: v2 keeps no time log
    for e in export.progress_events:
        if settle("progress_events", "progress_event", str(e.id)):
            stats["progress_events"].skip("v2 keeps no time log")
            record("progress_event", str(e.id), e.node_id, node_info(e.node_id)[0], note="reported")
    for s in export.study_sessions:
        if settle("study_sessions", "study_session", str(s.id)):
            stats["study_sessions"].skip("v2 keeps no time log")
            record("study_session", str(s.id), s.node_id, node_info(s.node_id)[0], note="reported")
    session.add_all(records)
    session.flush()

    settings_report = _settings(account, export)
    session.flush()

    used_nodes = {
        nid
        for nid in (
            [p.node_id for p in export.progress]
            + [n.node_id for n in export.notes]
            + [e.node_id for e in export.revision_events]
            + [e.node_id for e in export.progress_events]
            + [s.node_id for s in export.study_sessions if s.node_id]
        )
    }
    by_kind = {"path": 0, "title": 0, "parent": 0, "unmapped": 0}
    for nid in used_nodes:
        by_kind[mapping[nid].kind if nid in mapping else "unmapped"] += 1
    all_kind = {"path": 0, "title": 0, "parent": 0, "unmapped": 0}
    for hit in mapping.values():
        all_kind[hit.kind] += 1
    failed = [name for name, st in stats.items() if not st.balanced]
    new_rows = sum(st.imported for st in stats.values())
    report: dict[str, Any] = {
        "format": "castudy-v1-import-report/1",
        "dry_run": dry_run,
        "account": {"id": account.id, "auth_subject": account.auth_subject},
        "export": {"exported_at": export.exported_at.isoformat(), "counts": export.counts},
        "tables": {
            name: {
                "exported": st.exported,
                "imported": st.imported,
                "skipped": st.skipped,
                "already": st.already,
            }
            for name, st in stats.items()
        },
        "study_log_rows_new": new_logs,
        "nodes_used_by_data": by_kind,
        "nodes_all": all_kind,
        "unmapped": unmapped,
        "partial": partial,
        "settings": settings_report,
        "check": {"ok": not failed, "failed": failed},
    }
    return report, new_rows


def _settings(account: Account, export: V1Export) -> dict[str, Any]:
    """Apply v1 settings to fields still at v2's defaults; report fields that differ."""
    v1 = export.settings
    if v1 is None:
        return {"applied": [], "conflicts": [], "note": "v1 has no settings row"}
    defaults = StudySettings()
    current = StudySettings.model_validate({**account.settings, "exam_date": account.exam_date})
    wanted: dict[str, Any] = {
        "hours_per_week": v1.hours_per_week,
        "minutes_per_topic": v1.minutes_per_subtopic,
        "revision_intervals": v1.revision_intervals,
        "exam_date": v1.exam_start_date,
    }
    if v1.selected_paper_ids:
        wanted["papers"] = sorted({int(p.rsplit("P", 1)[-1]) for p in v1.selected_paper_ids})
    values = current.model_dump()
    applied: list[str] = []
    conflicts: list[dict[str, Any]] = []
    for name, value in wanted.items():
        if value is None or getattr(current, name) == value:
            continue
        if getattr(current, name) == getattr(defaults, name):
            values[name] = value
            applied.append(name)
        else:
            conflicts.append({"field": name, "v2": str(getattr(current, name)), "v1": str(value)})
    if applied:
        merged = StudySettings.model_validate(values)
        account.exam_date = merged.exam_date
        account.settings = merged.model_dump(mode="json", exclude={"exam_date"})
    return {"applied": applied, "conflicts": conflicts}
