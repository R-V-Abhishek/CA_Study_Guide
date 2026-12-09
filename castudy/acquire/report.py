"""`caf2 status`: the completeness report, built from the database only.

Matrix: for each category, rows are papers ("P1".."P6"), group-wise files ("G1"/"G2") or
"—" (neither); columns are the attempt, else the edition, else "—". A cell is
`have/discovered`: downloaded files over in-scope (not skipped) rows. Skipped rows are
summarised by reason instead.

Expected-but-absent cells (`expectations`), derived conservatively:
- Only RTPs, question papers and suggested answers have expectations: 6 papers per attempt.
- The expected attempts are the attempts from `CURRENT_SCHEME_FROM` up to `TARGET_ATTEMPT`
  for which at least one of those three categories lists a file, plus `TARGET_ATTEMPT`
  itself. An attempt is never inferred from the calendar or from other categories
  (notices, updates), because ICAI's attempt pattern changed and a guessed attempt would
  show false gaps.
- A paper counts as covered by its own file or by a group-wise file of its group
  (Group I = papers 1-3, Group II = papers 4-6).
- An uncovered paper is "not yet published" when the category lists nothing at all for
  that attempt, and "missing" when it lists other papers (a likely discovery gap).
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.acquire.models import CATEGORIES, CURRENT_SCHEME_FROM, TARGET_ATTEMPT
from castudy.acquire.scope import Facts, missing_metadata, target_editions
from castudy.db.models import ListingPage, SourceItem

PAPERS = range(1, 7)
GROUP_PAPERS = {1: (1, 2, 3), 2: (4, 5, 6)}
EXPECTED_CATEGORIES = ("rtp", "question_paper", "suggested_answer")
NOT_PUBLISHED = "not yet published"
MISSING = "missing"
MTP_DOC = "docs/owner/mtp-access.md"
NONE = "—"
LINK_DROP = 0.2  # U4: flag a listing that lost more than 20% of its links


@dataclass
class CategoryTable:
    category: str
    columns: list[str]
    rows: dict[str, dict[str, str]]  # row key → column → cell


@dataclass
class StatusReport:
    total: int = 0  # manifest rows, skipped included
    tables: list[CategoryTable] = field(default_factory=list)
    study_material: list[dict[str, Any]] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    missing_metadata: list[dict[str, Any]] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    listing_alerts: list[dict[str, Any]] = field(default_factory=list)
    mtp: dict[str, Any] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


def _row_key(row: SourceItem) -> str:
    if row.paper is not None:
        return f"P{row.paper}"
    if row.group_no is not None:
        return f"G{row.group_no}"
    return NONE


def _column(row: SourceItem) -> str:
    return row.attempt or row.edition or NONE


def _sort_key(key: str) -> tuple[int, str]:
    return (1, key) if key == NONE else (0, key)


def build_report(session: Session) -> StatusReport:
    rows = list(session.scalars(select(SourceItem).order_by(SourceItem.id)))
    active = [row for row in rows if row.status != "skipped"]
    report = StatusReport(total=len(rows))

    cells: dict[str, dict[tuple[str, str], list[int]]] = {}
    for row in active:
        cell = cells.setdefault(row.category, {}).setdefault((_row_key(row), _column(row)), [0, 0])
        cell[0] += row.status == "downloaded"
        cell[1] += 1
    tables: dict[str, dict[tuple[str, str], str]] = {
        category: {key: f"{have}/{found}" for key, (have, found) in grid.items()}
        for category, grid in cells.items()
    }
    for category, grid in expectations(active).items():
        tables.setdefault(category, {}).update(grid)
    for category in CATEGORIES:
        cats = tables.get(category)
        if not cats:
            continue
        columns = sorted({column for _, column in cats}, key=_sort_key)
        table: dict[str, dict[str, str]] = {}
        for (key, column), value in sorted(cats.items(), key=lambda item: _sort_key(item[0][0])):
            table.setdefault(key, {})[column] = value
        report.tables.append(CategoryTable(category, columns, table))

    chosen = target_editions(Facts.of_row(row) for row in rows)
    for paper in PAPERS:
        edition = chosen.get(paper)
        report.study_material.append(
            {
                "paper": paper,
                "edition": edition,
                "edition_pending": edition is None or edition < TARGET_ATTEMPT,
            }
        )

    for row in rows:
        if row.status == "failed" or row.last_error:
            report.failed.append(
                {"url": row.url, "category": row.category, "status": row.status,
                 "error": row.last_error}
            )  # fmt: skip
    for row in active:
        missing = missing_metadata(Facts.of_row(row))
        if missing:
            report.missing_metadata.append(
                {"url": row.url, "category": row.category, "title": row.title,
                 "missing": missing}
            )  # fmt: skip
    skipped = Counter(row.skip_reason or "" for row in rows if row.status == "skipped")
    report.skipped = dict(sorted(skipped.items()))

    for page in session.scalars(select(ListingPage).order_by(ListingPage.url)):
        previous = page.previous_link_count
        if page.link_count == 0:
            reason = "no files and no pages to follow"
        elif previous and page.link_count < previous * (1 - LINK_DROP):
            reason = f"links dropped from {previous} to {page.link_count}"
        else:
            continue
        report.listing_alerts.append({"url": page.url, "parser": page.parser, "alert": reason})

    report.mtp = mtp_status(rows)
    return report


def completeness_cells(report: StatusReport) -> list[dict[str, Any]]:
    """The matrix as flat cells for the API: `have/discovered`, or an expectation state."""
    states = {MISSING: "missing", NOT_PUBLISHED: "not_published"}
    cells: list[dict[str, Any]] = []
    for table in report.tables:
        for row, columns in table.rows.items():
            for column in table.columns:
                value = columns.get(column)
                if value is None:
                    continue
                cell: dict[str, Any] = {"category": table.category, "row": row, "column": column}
                if value in states:
                    cell.update(have=None, discovered=None, state=states[value])
                else:
                    have, found = (int(n) for n in value.split("/"))
                    cell.update(have=have, discovered=found,
                                state="ok" if have == found else "partial")  # fmt: skip
                cells.append(cell)
    return cells


def expectations(active: Sequence[SourceItem]) -> dict[str, dict[tuple[str, str], str]]:
    """Expected-but-absent cells for RTP / QP / SA (rule in the module docstring)."""
    attempts = {TARGET_ATTEMPT} | {
        row.attempt
        for row in active
        if row.category in EXPECTED_CATEGORIES
        and row.attempt is not None
        and CURRENT_SCHEME_FROM <= row.attempt <= TARGET_ATTEMPT
    }
    grids: dict[str, dict[tuple[str, str], str]] = {}
    for category in EXPECTED_CATEGORIES:
        grid: dict[tuple[str, str], str] = {}
        for attempt in sorted(attempts):
            listed = [r for r in active if r.category == category and r.attempt == attempt]
            covered: dict[int, str] = {}
            for row in listed:
                if row.paper is not None:
                    covered[row.paper] = f"P{row.paper}"
                elif row.group_no is not None:
                    for paper in GROUP_PAPERS[row.group_no]:
                        covered.setdefault(paper, f"in G{row.group_no}")
            for paper in PAPERS:
                label = covered.get(paper)
                if label is None:
                    grid[(f"P{paper}", attempt)] = MISSING if listed else NOT_PUBLISHED
                elif label.startswith("in "):
                    grid[(f"P{paper}", attempt)] = label
        grids[category] = grid
    return grids


def mtp_status(rows: Sequence[SourceItem]) -> dict[str, Any]:
    """MTP files held per attempt against 6 papers × 2 series.

    Attempts are those with any MTP row from `CURRENT_SCHEME_FROM` on, plus
    `TARGET_ATTEMPT` (its series may not be released yet). The top-level fields describe
    `TARGET_ATTEMPT`; `attempts` holds every attempt.
    """
    mtp = [row for row in rows if row.category == "mtp"]
    attempts = sorted(
        {TARGET_ATTEMPT}
        | {row.attempt for row in mtp if row.attempt and row.attempt >= CURRENT_SCHEME_FROM}
    )
    expected = [(paper, series) for paper in PAPERS for series in ("S1", "S2")]
    per_attempt: dict[str, dict[str, Any]] = {}
    lines: list[str] = []
    for attempt in attempts:
        listed = [row for row in mtp if row.attempt == attempt]
        have = {
            (row.paper, row.part)
            for row in listed
            if row.status == "downloaded" and row.paper is not None and row.part in ("S1", "S2")
        }
        missing = [f"P{paper} {part}" for paper, part in expected if (paper, part) not in have]
        per_attempt[attempt] = {"held": len(have), "expected": 12, "missing": missing}
        if not mtp:
            line = f"MTP {attempt}: 0/12 — awaiting owner MTP page/files — see {MTP_DOC}"
        elif not listed:
            line = f"MTP {attempt}: 0/12 — not yet published"
        else:
            line = f"MTP {attempt}: {len(have)}/12 paper-series held"
            pending = sum(row.status != "downloaded" for row in listed)
            if pending:
                line += f"; {pending} listed but not downloaded"
            if missing:
                line += f"; missing {', '.join(missing)} (owner import, see {MTP_DOC})"
        lines.append(line)
    target = per_attempt[TARGET_ATTEMPT]
    return {"attempt": TARGET_ATTEMPT, **target, "attempts": per_attempt,
            "line": lines[attempts.index(TARGET_ATTEMPT)], "lines": lines}  # fmt: skip


def _table_text(columns: list[str], rows: list[list[str]]) -> list[str]:
    widths = [max(len(line[i]) for line in [columns, *rows]) for i in range(len(columns))]
    out = ["  ".join(text.ljust(width) for text, width in zip(columns, widths, strict=True))]
    out.extend(
        "  ".join(text.ljust(width) for text, width in zip(line, widths, strict=True))
        for line in rows
    )
    return [line.rstrip() for line in out]


def render_text(report: StatusReport) -> str:
    lines: list[str] = [f"Completeness report (target attempt {TARGET_ATTEMPT})", ""]
    if not report.total:
        lines += ["No files discovered yet: run `caf2 fetch`.", ""]
    for table in report.tables:
        lines.append(f"[{table.category}]  cells: have/discovered")
        body = [
            [key, *(cells.get(column, "") for column in table.columns)]
            for key, cells in table.rows.items()
        ]
        lines += _table_text(["", *table.columns], body)
        lines.append("")

    lines.append("Study material editions:")
    for entry in report.study_material:
        if entry["edition"] is None:
            lines.append(f"  P{entry['paper']}: none discovered")
            continue
        note = "  edition_pending (target edition not yet published)" * entry["edition_pending"]
        lines.append(f"  P{entry['paper']}: edition {entry['edition']}{note}")
    lines.append("")

    lines += report.mtp["lines"]
    lines.append("")

    lines.append(f"Failed ({len(report.failed)}):")
    lines += [f"  [{f['category']}] {f['url']}: {f['error']}" for f in report.failed]
    lines.append(f"Missing required metadata ({len(report.missing_metadata)}):")
    lines += [
        f"  [{m['category']}] {m['title']} — {', '.join(m['missing'])} — {m['url']}"
        for m in report.missing_metadata
    ]
    lines.append(f"Skipped by reason ({sum(report.skipped.values())}):")
    lines += [f"  {reason}: {count}" for reason, count in report.skipped.items()]
    lines.append(f"Listing alerts ({len(report.listing_alerts)}):")
    lines += [f"  {a['url']} ({a['parser']}): {a['alert']}" for a in report.listing_alerts]
    return "\n".join(lines) + "\n"
