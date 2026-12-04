from itertools import count
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.acquire.report import build_report, render_text
from castudy.db.models import ListingPage, SourceItem

CDN = "https://resource.cdn.icai.org"
_ids = count(1)


def item(category: str, status: str = "downloaded", **fields: Any) -> SourceItem:
    n = next(_ids)
    defaults: dict[str, Any] = {"role": "question"} if category == "rtp" else {}
    if status == "downloaded":
        defaults["sha256"] = f"{n:064x}"
    if status == "skipped":
        defaults["skip_reason"] = fields.pop("reason")
    if status == "failed":
        defaults["last_error"] = fields.pop("error")
    return SourceItem(
        url=f"{CDN}/{n}.pdf", listing_url="https://www.icai.org/post/x", category=category,
        title=f"file {n}", status=status, **{**defaults, **fields},
    )  # fmt: skip


def page(url: str, links: int, previous: int | None) -> ListingPage:
    return ListingPage(
        url=url, parser="toy", content_sha256="0" * 64, link_count=links,
        previous_link_count=previous,
    )  # fmt: skip


def seed(engine: Engine) -> None:
    rows = [
        *(item("rtp", paper=p, attempt="2026-11") for p in range(1, 6)),
        item("rtp", "discovered", paper=1, attempt="2026-05"),
        item("question_paper", group_no=1, attempt="2026-11", role="question"),
        item("study_material", paper=1, edition="2027-05", part="M1"),
        item("study_material", paper=2, edition="2026-05", part="M1"),
        item("study_material", "skipped", paper=1, edition="2026-11", reason="older edition"),
        item("rtp", "skipped", paper=1, attempt="2026-11", language="hi", reason="hindi"),
        item("rtp", "skipped", paper=2, attempt="2026-11", language="hi", reason="hindi"),
        item("rtp", "skipped", paper=2, attempt="2023-11", reason="old scheme"),
        item("case_scenario", "failed", paper=4, edition="2026-05", error="HTTP 404"),
        item("rtp", "discovered", paper=3, attempt="2026-05", role=None),
    ]
    pages = [
        page("https://a/empty", 0, 4),
        page("https://a/drop", 7, 10),
        page("https://a/ok", 9, 10),
    ]
    with Session(engine) as session:
        session.add_all([*rows, *pages])
        session.commit()


def test_report_sections(engine: Engine) -> None:
    seed(engine)
    with Session(engine) as session:
        report = build_report(session)
    tables = {table.category: table for table in report.tables}

    rtp = tables["rtp"]
    assert rtp.columns == ["2026-05", "2026-11", "2027-05"]
    assert rtp.rows["P1"] == {"2026-05": "0/1", "2026-11": "1/1", "2027-05": "not yet published"}
    assert rtp.rows["P6"]["2026-11"] == "missing"  # other papers are out: a likely gap
    assert rtp.rows["P3"]["2026-05"] == "0/1"
    assert rtp.rows["P2"]["2026-05"] == "missing"
    qp = tables["question_paper"]
    assert qp.rows["G1"] == {"2026-11": "1/1"}
    assert qp.rows["P2"]["2026-11"] == "in G1" and qp.rows["P5"]["2026-11"] == "missing"
    sa = tables["suggested_answer"]
    assert set(sa.rows["P4"].values()) == {"not yet published"}

    assert report.study_material[0] == {"paper": 1, "edition": "2027-05", "edition_pending": False}
    assert report.study_material[1] == {"paper": 2, "edition": "2026-05", "edition_pending": True}
    assert report.skipped == {"hindi": 2, "old scheme": 1, "older edition": 1}
    assert [f["error"] for f in report.failed] == ["HTTP 404"]
    assert [m["missing"] for m in report.missing_metadata] == [["role"]]
    assert [a["url"] for a in report.listing_alerts] == ["https://a/drop", "https://a/empty"]
    assert "awaiting owner MTP page/files" in report.mtp["line"]

    text = render_text(report)
    for expected in (
        "[rtp]",
        "not yet published",
        "P2: edition 2026-05  edition_pending",
        "Failed (1):",
        "HTTP 404",
        "Missing required metadata (1):",
        "role",
        "  hindi: 2",
        "  old scheme: 1",
        "links dropped from 10 to 7",
        "no files and no pages to follow",
        "awaiting owner MTP page/files — see docs/owner/mtp-access.md",
    ):
        assert expected in text, expected


def test_mtp_progress(engine: Engine) -> None:
    with Session(engine) as session:
        session.add_all(
            [
                item("mtp", paper=1, attempt="2027-05", part="S1", role="question"),
                item("mtp", paper=1, attempt="2027-05", part="S1", role="answer"),
                item("mtp", "discovered", paper=2, attempt="2027-05", part="S2", role="question"),
            ]
        )
        session.commit()
        report = build_report(session)
    assert report.mtp["held"] == 1 and len(report.mtp["missing"]) == 11
    assert report.mtp["line"].startswith("MTP 2027-05: 1/12 paper-series held; 1 listed")


def test_mtp_progress_for_past_attempts(engine: Engine) -> None:
    with Session(engine) as session:
        session.add_all(
            [
                item("mtp", paper=paper, attempt="2025-09", part=part, role="question")
                for paper in range(1, 7)
                for part in ("S1", "S2")
            ]
            + [
                item("mtp", paper=1, attempt="2024-05", part="S1", role="question"),
                item("mtp", paper=1, attempt="2023-11", part="S1", role="question"),
            ]
        )
        session.commit()
        report = build_report(session)
    assert list(report.mtp["attempts"]) == ["2024-05", "2025-09", "2027-05"]
    assert report.mtp["attempts"]["2025-09"] == {"held": 12, "expected": 12, "missing": []}
    assert report.mtp["held"] == 0
    assert report.mtp["line"] == "MTP 2027-05: 0/12 — not yet published"
    text = render_text(report)
    assert "MTP 2025-09: 12/12 paper-series held\n" in text
    assert "MTP 2024-05: 1/12 paper-series held; missing P1 S2" in text


def test_empty_database(engine: Engine) -> None:
    with Session(engine) as session:
        text = render_text(build_report(session))
    assert "No files discovered yet" in text
    assert "[rtp]" in text and "not yet published" in text  # the target attempt is expected
