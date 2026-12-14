"""`caf2 sheets load` and `caf2 sheets status` (R1 contract 4, step 6).

Loading is an idempotent upsert of one sheet into `sheet`, `sheet_block` and `sheet_cite`:

- draft: it loaded, but a check from K1-K7 fails;
- checked: K1-K7 pass;
- verified: also every block has a good verdict from the verifier (`ok`, `computed_ok`, or
  `printed_error` on a `printed` block);
- published: also the integrator's golden check found 0 failures over at least 10% of the
  blocks, and every `printed` block is `ok` or `printed_error`.

Re-loading a sheet whose blocks have not changed keeps its blocks, and so its flags. Changed
blocks are replaced in one transaction (flags on them cascade away; the loader warns how many).
"""

import hashlib
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION
from castudy.db.models import (
    Concept,
    Document,
    ExamMark,
    ExamSlot,
    Flag,
    Sheet,
    SheetBlock,
    SheetCite,
)
from castudy.sheets.brief import page_rows
from castudy.sheets.checks import (
    GOOD_VERDICTS,
    BlockRef,
    Report,
    TemmlUnavailable,
    Verdicts,
    block_refs,
    cite_set,
    parse_sheet,
    render_tex,
    run_checks,
)
from castudy.sheets.schema import FORMAT_VERSION

GOLDEN_SHARE = 0.10  # the integrator checks at least this share of the blocks
PUBLISH_PRINTED = frozenset({"ok", "printed_error"})


class LoadError(Exception):
    """The file can't be loaded at all (invalid, or it cites documents that don't exist)."""


@dataclass
class LoadResult:
    sheet_id: int
    status: str
    created: bool
    blocks_replaced: bool
    flags_dropped: int
    report: Report
    unmet: list[str] = field(default_factory=list)  # what stands between this and `published`
    warnings: list[str] = field(default_factory=list)


def _good(ref: BlockRef, verdicts: Verdicts) -> bool:
    found = verdicts.blocks.get(ref.key)
    if found is None:
        return False
    return found.verdict in GOOD_VERDICTS or (
        ref.kind == "printed" and found.verdict == "printed_error"
    )


def decide(
    report: Report, refs: list[BlockRef], verdicts: Verdicts | None
) -> tuple[str, list[str]]:
    """The status a sheet earns, and every condition still unmet for `published`."""
    unmet: list[str] = []
    if not report.passed:
        unmet.append(f"checks failing: {', '.join(report.failed())}")
    if verdicts is None or not verdicts.blocks:
        unmet.append("no verifier verdicts")
    else:
        keys = {r.key for r in refs}
        unmet += [f"verdict for unknown block {k}" for k in sorted(verdicts.blocks.keys() - keys)]
        for ref in refs:
            found = verdicts.blocks.get(ref.key)
            if found is None:
                unmet.append(f"block {ref.key} has no verdict")
            elif not _good(ref, verdicts):
                unmet.append(f"block {ref.key} verdict is {found.verdict}")
    verified = report.passed and not unmet
    if verified and verdicts is not None:
        golden = verdicts.golden
        needed = math.ceil(GOLDEN_SHARE * len(refs))
        if golden is None:
            unmet.append("no golden check")
        else:
            if golden.failures:
                unmet.append(f"golden check has {golden.failures} failures")
            if golden.checked < needed:
                unmet.append(f"golden check covered {golden.checked} blocks, {needed} needed")
        for ref in refs:
            found = verdicts.blocks[ref.key]
            if ref.kind == "printed" and found.verdict not in PUBLISH_PRINTED:
                unmet.append(f"printed block {ref.key} must be ok or printed_error")
    if not report.passed:
        return "draft", unmet
    if not verified:
        return "checked", unmet
    return ("published" if not unmet else "verified"), unmet


def _comparable(body: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in body.items() if k != "mathml"}


def _signature(session: Session, pages: set[tuple[int, int]]) -> str:
    rows = page_rows(session, pages)
    digest = hashlib.sha256()
    for key in sorted(rows):
        digest.update(f"{key[0]}:{key[1]}\n{rows[key].text}\n".encode())
    return digest.hexdigest()


def _stored_verdicts(sheet: Sheet, blocks: list[SheetBlock], refs: list[BlockRef]) -> Verdicts:
    golden = sheet.checks.get("golden")
    found: dict[str, Any] = {}
    for block, ref in zip(blocks, refs, strict=True):
        if block.verify:
            found[ref.key] = {
                "verdict": block.verify["verdict"],
                "note": block.verify.get("note", ""),
            }
    return Verdicts.model_validate(
        {"verifier": sheet.verified_by, "blocks": found, "golden": golden}
    )


def load_sheet(session: Session, raw: str, verdicts: Verdicts | None = None) -> LoadResult:
    """Upsert one sheet file. The caller owns the transaction (commit on success)."""
    sheet, failures = parse_sheet(raw)
    if sheet is None:
        raise LoadError("K1 schema: " + "; ".join(f.message for f in failures))
    concept = session.get(Concept, sheet.concept_id)
    if concept is None:
        raise LoadError(f"concept {sheet.concept_id} does not exist")
    refs = block_refs(sheet)
    cited = {c for r in refs for c in cite_set(r.data)}
    cited |= {(c.document_id, c.page) for s in sheet.sections for c in s.cites}
    known = set(session.scalars(select(Document.id).where(Document.id.in_({d for d, _ in cited}))))
    if missing := sorted({d for d, _ in cited} - known):
        raise LoadError(f"cites documents that do not exist: {missing}")

    existing = session.scalar(select(Sheet).where(Sheet.concept_id == concept.id))
    old_blocks: list[SheetBlock] = []
    if existing is not None:
        old_blocks = list(
            session.scalars(
                select(SheetBlock)
                .where(SheetBlock.sheet_id == existing.id)
                .order_by(SheetBlock.ordinal)
            )
        )
    new_bodies = [(r.section, r.kind, r.data) for r in refs]
    unchanged = existing is not None and [
        (b.section_no, b.kind, _comparable(b.body)) for b in old_blocks
    ] == [(s, k, d) for s, k, d in new_bodies]
    effective = verdicts
    if effective is None and existing is not None and unchanged:
        effective = _stored_verdicts(existing, old_blocks, refs)

    report, _ = run_checks(session, raw, effective)
    status, unmet = decide(report, refs, effective)
    warnings: list[str] = []

    mathml: dict[str, str] = {}
    formulas = [r for r in refs if r.kind == "formula"]
    if formulas:
        try:
            rendered = render_tex([r.data["tex"] for r in formulas])
            mathml = {
                r.key: o["mathml"] for r, o in zip(formulas, rendered, strict=True) if o["ok"]
            }
        except TemmlUnavailable as exc:
            warnings.append(f"no MathML stored: {exc}")

    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "paper": concept.paper,
        "edition": concept.edition,
        "title": sheet.title,
        "format_version": FORMAT_VERSION,
        "status": status,
        "source_signature": _signature(session, cited),
        "checks": {
            **report.to_json(),
            "golden": effective.golden.model_dump() if effective and effective.golden else None,
            "unmet": unmet,
        },
        "sections": [
            {
                "number": sec.number,
                "title": sec.title,
                "subtitle": sec.subtitle,
                "cites": [c.model_dump() for c in sec.cites],
            }
            for sec in sheet.sections
        ],
        "omitted": [o.model_dump(mode="json") for o in sheet.omitted],
        "verified_by": effective.verifier
        if effective and status in ("verified", "published")
        else None,
    }
    if effective and effective.drafter:
        values["drafted_by"] = effective.drafter
    values["verified_at"] = (
        (existing.verified_at if existing and unchanged and existing.verified_at else now)
        if status in ("verified", "published")
        else None
    )
    values["published_at"] = (
        (existing.published_at if existing and unchanged and existing.published_at else now)
        if status == "published"
        else None
    )

    created = existing is None
    if existing is None:
        row = Sheet(concept_id=concept.id, **values)
        session.add(row)
    else:
        row = existing
        for name, value in values.items():
            setattr(row, name, value)
    session.flush()

    flags_dropped = 0
    replaced = not unchanged
    if not unchanged:
        if old_blocks:
            ids = [b.id for b in old_blocks]
            flags_dropped = (
                session.scalar(
                    select(func.count()).select_from(Flag).where(Flag.sheet_block_id.in_(ids))
                )
                or 0
            )
            session.execute(delete(SheetBlock).where(SheetBlock.id.in_(ids)))
            session.flush()
        if flags_dropped:
            warnings.append(f"{flags_dropped} flags on replaced blocks were dropped")
        old_blocks = []
        for ordinal, ref in enumerate(refs, 1):
            body = dict(ref.data)
            if ref.key in mathml:
                body["mathml"] = mathml[ref.key]
            block = SheetBlock(
                sheet_id=row.id, ordinal=ordinal, section_no=ref.section, kind=ref.kind, body=body
            )
            session.add(block)
            old_blocks.append(block)
        session.flush()
        for block, ref in zip(old_blocks, refs, strict=True):
            for document_id, page in sorted(cite_set(ref.data)):
                session.add(SheetCite(block_id=block.id, document_id=document_id, page_no=page))
    for block, ref in zip(old_blocks, refs, strict=True):
        found = effective.blocks.get(ref.key) if effective else None
        block.verify = (
            {"verdict": found.verdict, "note": found.note, "model": effective.verifier}
            if found and effective
            else None
        )
    session.flush()
    return LoadResult(row.id, status, created, replaced, flags_dropped, report, unmet, warnings)


# --------------------------------------------------------------------------- status


@dataclass(frozen=True)
class StatusRow:
    path: str
    title: str
    sheet: str  # status, or "-"
    blocks: int
    checks: str
    marks: float  # exam marks attributed to the unit or below
    attempts: int
    chapter_marks: float  # marks only resolved to the unit's chapter (shared by its units)


def _checks_text(checks: dict[str, Any] | None) -> str:
    if not checks or "checks" not in checks:
        return "-"
    failed = [k for k, v in checks["checks"].items() if v["status"] != "pass"]
    return "K1-K7 ok" if not failed else "fail " + ",".join(failed)


def status_rows(
    session: Session, paper: int | None = None, edition: str = EDITION
) -> list[StatusRow]:
    query = select(Concept).where(Concept.edition == edition, Concept.kind.in_(["unit", "chapter"]))
    if paper is not None:
        query = query.where(Concept.paper == paper)
    concepts = sorted(session.scalars(query), key=lambda c: (c.paper, _natural(c.path)))
    parents = {c.parent_id for c in concepts}
    chapters = {c.id: c for c in concepts if c.kind == "chapter"}
    # a chapter with units is judged through them; one without is its own sheet unit
    targets = [c for c in concepts if c.kind == "unit" or c.id not in parents]

    marks: dict[int, Decimal] = {}
    attempts: dict[int, set[str]] = {}
    for concept_id, mark, attempt in session.execute(
        select(ExamMark.concept_id, ExamMark.marks, ExamSlot.attempt)
        .join(ExamSlot, ExamMark.slot_id == ExamSlot.id)
        .where(ExamMark.concept_id.is_not(None))
    ):
        if concept_id is None:
            continue
        marks[concept_id] = marks.get(concept_id, Decimal(0)) + (mark or Decimal(0))
        attempts.setdefault(concept_id, set()).add(attempt)
    all_paths = {
        c.id: c.path for c in session.scalars(select(Concept).where(Concept.edition == edition))
    }
    sheets = {s.concept_id: s for s in session.scalars(select(Sheet))}
    counts = {
        sheet_id: n
        for sheet_id, n in session.execute(
            select(SheetBlock.sheet_id, func.count()).group_by(SheetBlock.sheet_id)
        )
    }
    rows: list[StatusRow] = []
    for concept in targets:
        under = [
            i for i, p in all_paths.items() if p == concept.path or p.startswith(f"{concept.path}/")
        ]
        unit_marks = sum((marks.get(i, Decimal(0)) for i in under), Decimal(0))
        unit_attempts = set().union(*(attempts.get(i, set()) for i in under))
        chapter = chapters.get(concept.id) or next(
            (c for c in chapters.values() if concept.path.startswith(f"{c.path}/")), None
        )
        chapter_only = (
            marks.get(chapter.id, Decimal(0)) if chapter and chapter is not concept else Decimal(0)
        )
        sheet = sheets.get(concept.id)
        rows.append(
            StatusRow(
                concept.path,
                concept.title,
                sheet.status if sheet else "-",
                counts.get(sheet.id, 0) if sheet else 0,
                _checks_text(sheet.checks) if sheet else "-",
                float(unit_marks),
                len(unit_attempts),
                float(chapter_only),
            )
        )
    return rows


def _natural(path: str) -> list[tuple[str, int]]:
    return [(p[:1], int(p[1:]) if p[1:].isdigit() else 0) for p in path.split("/")]


def render_status(rows: list[StatusRow]) -> str:
    header = (
        f"{'unit':<18}{'sheet':<11}{'blocks':>6}  {'checks':<12}"
        f"{'marks':>7}{'att':>4}{'ch-only':>9}  title"
    )
    lines = [header]
    for r in rows:
        lines.append(
            f"{r.path:<18}{r.sheet:<11}{r.blocks:>6}  {r.checks:<12}{r.marks:>7g}{r.attempts:>4}"
            f"{r.chapter_marks:>9g}  {r.title[:48]}"
        )
    done = sum(1 for r in rows if r.sheet == "published")
    lines.append(f"{len(rows)} units, {done} published")
    return "\n".join(lines)
