"""A synthetic v1 export for tests (B4 lane C). Node names mirror B3's fixture tree titles.

Cases it covers (see `castudy.testing.concepts.fixture_trees`):
- P1 unit 1 (Ind AS 2) fully done with subtopics and revisions: logged, cascades to its topics;
- P1 unit 2 matches by fuzzy title and has one topic not done: never marked;
- P1 chapter 2 maps by path; two of its topics ("Sale and leaseback", ...) map by parent only;
- P4 chapter 2 has one done and one undone child: the chapter and its topic are not marked;
- a P6 chapter (v1 has 27, v2 only 3) that maps nowhere, with a note on it.
"""

from copy import deepcopy
from typing import Any

IST = "+05:30"
USER_SUBJECT = "auth0|v1-owner"


def _at(day: str, hour: int = 10) -> str:
    return f"{day}T{hour:02d}:00:00{IST}"


def synthetic_export() -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []

    def node(id_: str, paper: str, parent: str | None, level: str, name: str) -> str:
        nodes.append(
            {
                "id": id_,
                "paper_id": f"s2023.{paper}",
                "parent_id": parent,
                "level": level,
                "name": name,
                "seq": len(nodes) + 1,
                "status": "active",
            }
        )
        return id_

    node("P1-M1", "P1", None, "module", "MODULE 1")
    node("P1-C1", "P1", "P1-M1", "chapter", "Chapter 1: Ind AS on Assets")
    node("P1-U1", "P1", "P1-C1", "unit", "Ind AS 2 - Inventories")
    node("P1-U1T1", "P1", "P1-U1", "topic", "1.1 Measurement of inventories")
    node("P1-U1T1S1", "P1", "P1-U1T1", "subtopic", "Cost of purchase")
    node("P1-U1T1S2", "P1", "P1-U1T1", "subtopic", "Net realisable value")
    node("P1-U1T2", "P1", "P1-U1", "topic", "1.2 Cost formulas")
    node("P1-U2", "P1", "P1-C1", "unit", "Ind AS 16 Property, Plant & Equipment")
    node("P1-U2T1", "P1", "P1-U2", "topic", "Initial recognition")
    node("P1-U2T2", "P1", "P1-U2", "topic", "Depreciation")
    node("P1-C2", "P1", "P1-M1", "chapter", "Chapter 2: Ind AS 116 Leases")
    node("P1-C2T1", "P1", "P1-C2", "topic", "Lessee accounting")
    node("P1-C2T2", "P1", "P1-C2", "topic", "Classification of leases by lessor")
    node("P1-C2T3", "P1", "P1-C2", "topic", "Sale and leaseback")
    node("P4-M1", "P4", None, "module", "MODULE 1")
    node("P4-C1", "P4", "P4-M1", "chapter", "Chapter 1: Capital Gains")
    node("P4-C1T1", "P4", "P4-C1", "topic", "Charge of capital gains - Section 67")
    node("P4-C2", "P4", "P4-M1", "chapter", "Chapter 2: Deduction of Tax at Source")
    node("P4-C2T1", "P4", "P4-C2", "topic", "TDS on salary")
    node("P4-C2T2", "P4", "P4-C2", "topic", "TDS on dividends")
    node("P6-C9", "P6", None, "chapter", "Case Study Analysis")
    node("P6-C9T1", "P6", "P6-C9", "topic", "Reading a case")

    def prog(node_id: str, status: str, day: str | None) -> dict[str, Any]:
        return {
            "node_id": node_id,
            "status": status,
            "status_changed_at": _at(day or "2026-10-01"),
            "first_done_at": _at(day) if status == "done" and day else None,
            "last_revised_at": None,
            "verify_flag": False,
        }

    progress = [
        prog("P1-U1T1S1", "done", "2026-10-02"),
        prog("P1-U1T1S2", "done", "2026-10-03"),
        prog("P1-U1T2", "done", "2026-10-04"),
        prog("P1-U2T1", "done", "2026-10-05"),
        prog("P1-U2T2", "in_progress", None),
        prog("P1-C2T1", "done", "2026-10-06"),
        prog("P1-C2T2", "done", "2026-10-07"),
        prog("P1-C2T3", "done", "2026-10-08"),
        prog("P4-C1T1", "done", "2026-10-09"),
        prog("P4-C2T1", "done", "2026-10-10"),
        prog("P6-C9T1", "done", "2026-10-11"),
    ]
    revisions = [
        ("P1-U1T1S1", "2026-10-12"),
        ("P1-U1T1S1", "2026-10-30"),
        ("P1-U1T1S2", "2026-10-13"),
        ("P1-U1T1S2", "2026-11-02"),
        ("P1-U1T2", "2026-10-14"),
        ("P1-U1T2", "2026-11-03"),
        ("P1-U1T2", "2026-11-20"),
        ("P1-U1T2", "2026-12-01"),
        ("P1-U2T1", "2026-10-15"),
    ]
    revision_events = [
        {"id": i, "node_id": n, "outcome": "ok", "at": _at(d, 18)}
        for i, (n, d) in enumerate(revisions, 1)
    ]
    notes = [
        {
            "node_id": "P1-U1T2",
            "body": "FIFO or weighted average; no LIFO.\nRemember: ₹ & <b>x</b>",
            "updated_at": _at("2026-10-20"),
        },
        {
            "node_id": "P1-C2T2",
            "body": "Lessor: finance vs operating.",
            "updated_at": _at("2026-10-21"),
        },
        {"node_id": "P6-C9T1", "body": "Skim the facts first.", "updated_at": _at("2026-10-22")},
    ]
    export: dict[str, Any] = {
        "format": "castudy-v1-export/1",
        "exported_at": _at("2026-12-06"),
        "source": {"alembic_revision": "synthetic", "host": "test"},
        "user": {
            "id": 1,
            "name": "Owner",
            "email": "owner@example.test",
            "issuer": "https://example.test/",
            "subject": USER_SUBJECT,
        },
        "settings": {
            "target_attempt_id": "2027-05",
            "selected_paper_ids": ["s2023.P1", "s2023.P4", "s2023.P6"],
            "exam_start_date": "2027-05-02",
            "hours_per_week": 25.0,
            "minutes_per_subtopic": 50,
            "revision_intervals": [2, 6, 20, 50],
        },
        "progress": progress,
        "progress_events": [
            {
                "id": i,
                "node_id": "P1-U1T2",
                "from_status": None,
                "to_status": "done",
                "at": _at("2026-10-04"),
            }
            for i in (1, 2, 3)
        ],
        "notes": notes,
        "revision_events": revision_events,
        "mock_tests": [
            {
                "id": 1,
                "paper_id": "s2023.P1",
                "attempt_id": "2027-05",
                "label": "Mock 1",
                "score": 52.5,
                "max_score": 100.0,
                "taken_on": "2026-11-15",
                "notes": "Ran out of time",
            }
        ],
        "study_sessions": [
            {
                "id": 1,
                "node_id": "P1-U1T2",
                "started_at": _at("2026-10-04", 9),
                "ended_at": _at("2026-10-04", 10),
                "minutes": 50,
            },
            {
                "id": 2,
                "node_id": None,
                "started_at": _at("2026-10-05", 9),
                "ended_at": None,
                "minutes": None,
            },
        ],
        "papers": [
            {"id": "s2023.P1", "code": "P1", "name": "Financial Reporting"},
            {"id": "s2023.P4", "code": "P4", "name": "Direct Tax Laws"},
            {"id": "s2023.P6", "code": "P6", "name": "Integrated Business Solutions"},
        ],
        "nodes": nodes,
    }
    return with_counts(export)


def with_counts(export: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(export)
    tables = (
        "progress", "progress_events", "notes", "revision_events",
        "mock_tests", "study_sessions", "nodes", "papers",
    )  # fmt: skip
    out["counts"] = {t: len(out[t]) for t in tables}
    return out
