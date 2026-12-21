"""Checks K1-K7 on a drafted sheet (R1 contract 3). Deterministic: no LLM, no network.

K1 schema, K2 citations resolve, K3 grounding, K4 formulas render, K5 coverage, K6 size,
K7 not a copy. K2-K7 need the database (page text, topic spans, exam marks), so a sheet that
fails K1 is not checked further. K3 prototype: data/spikes/R1/s2/ground.py (spike S2).

Verdict relaxations (contract 3): a block the verifier marked `computed_ok` may carry figures in
its example steps and answer that the pages don't print.
"""

import json
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.db.models import Concept, Document, ExamMark, ExamSlot, Item
from castudy.sheets.brief import (
    A4_CHARS,
    CHARS_PER_PAGE,
    MAX_A4,
    MIN_A4,
    BriefError,
    Scope,
    concept_scope,
    page_rows,
)
from castudy.sheets.schema import MAX_BLOCK_CHARS, Sheet

CHECKS = ("K1", "K2", "K3", "K4", "K5", "K6", "K7")
TITLES = {
    "K1": "Schema",
    "K2": "Citations resolve",
    "K3": "Grounding",
    "K4": "Formulas",
    "K5": "Coverage",
    "K6": "Size",
    "K7": "Not a copy",
}
COPY_RUN = 25  # K7: words
TEMML_SCRIPT = Path(__file__).parents[2] / "web" / "scripts" / "temml-check.mjs"

Verdict = Literal["ok", "wrong", "unsupported", "incomplete", "printed_error", "computed_ok"]
GOOD_VERDICTS: frozenset[str] = frozenset({"ok", "computed_ok"})


class BlockVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    verdict: Verdict
    note: str = ""


class Golden(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    checked: int
    failures: int


class Verdicts(BaseModel):
    """Verifier and integrator findings: `{"verifier", "blocks": {"1.2": {...}}, "golden"}`."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    verifier: str | None = None
    drafter: str | None = None
    blocks: dict[str, BlockVerdict] = {}
    golden: Golden | None = None


# --------------------------------------------------------------------------- report


@dataclass
class Failure:
    block: str | None  # "<section>.<block>", or None for the sheet as a whole
    message: str


@dataclass
class CheckResult:
    status: Literal["pass", "fail", "skipped"]
    failures: list[Failure] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # warnings that don't fail the check


@dataclass
class Report:
    checks: dict[str, CheckResult]
    block_kinds: dict[str, str] = field(default_factory=dict)  # "1.2" -> kind
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(c.status == "pass" for c in self.checks.values())

    def failed(self) -> list[str]:
        return [k for k, c in self.checks.items() if c.status != "pass"]

    def to_json(self) -> dict[str, Any]:
        blocks: dict[str, dict[str, Any]] = {
            b: {"kind": kind, "failed": {}} for b, kind in self.block_kinds.items()
        }
        for code, result in self.checks.items():
            for f in result.failures:
                if f.block is not None and f.block in blocks:
                    blocks[f.block]["failed"].setdefault(code, []).append(f.message)
        return {
            "passed": self.passed,
            "checks": {
                code: {
                    "title": TITLES[code],
                    "status": r.status,
                    "failures": [{"block": f.block, "message": f.message} for f in r.failures],
                    "notes": r.notes,
                }
                for code, r in self.checks.items()
            },
            "blocks": blocks,
            "stats": self.stats,
        }

    def summary(self) -> str:
        lines = []
        for code, r in self.checks.items():
            detail = {"pass": "pass", "skipped": "skipped (K1 failed)"}.get(
                r.status, f"FAIL ({len(r.failures)})"
            )
            lines.append(f"{code} {TITLES[code]:<18} {detail}")
            lines += [f"    {f.block or 'sheet'}: {f.message}" for f in r.failures]
            lines += [f"    note: {n}" for n in r.notes]
        lines.append("PASS" if self.passed else f"FAIL: {', '.join(self.failed())}")
        return "\n".join(lines)


# --------------------------------------------------------------------------- helpers

# Text that belongs to a block but is not prose.
_SKIP_KEYS = {
    "cites",
    "id",
    "encodes",
    "comment_ids",
    "exam_item_ids",
    "kind",
    "layout",
    "side",
    "form",
    "mathml",
}


def _strings(obj: Any, skip: frozenset[str] = frozenset()) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, list):
        return [s for x in obj for s in _strings(x, skip)]
    if isinstance(obj, dict):
        return [
            s
            for k, v in obj.items()
            if k not in _SKIP_KEYS and k not in skip
            for s in _strings(v, skip)
        ]
    return []


def prose(block: dict[str, Any]) -> list[str]:
    """Text a reader sees (no TeX source), for K6 and K7."""
    return _strings(block, frozenset({"tex", "symbol"}))


def cite_set(obj: Any) -> set[tuple[int, int]]:
    found: set[tuple[int, int]] = set()
    if isinstance(obj, dict):
        for c in obj.get("cites") or []:
            found.add((int(c["document_id"]), int(c["page"])))
        for v in obj.values():
            found |= cite_set(v)
    elif isinstance(obj, list):
        for x in obj:
            found |= cite_set(x)
    return found


@dataclass(frozen=True)
class BlockRef:
    key: str  # "<section>.<block>"
    section: int
    position: int
    data: dict[str, Any]
    pages: frozenset[tuple[int, int]]  # what grounding and copying are measured against

    @property
    def kind(self) -> str:
        return str(self.data["kind"])


def block_refs(sheet: Sheet) -> list[BlockRef]:
    sections = sheet.model_dump(mode="json", exclude_none=True)["sections"]
    refs: list[BlockRef] = []
    for s_no, section in enumerate(sections, 1):
        for b_no, data in enumerate(section["blocks"], 1):
            refs.append(BlockRef(f"{s_no}.{b_no}", s_no, b_no, data, frozenset(cite_set(data))))
    by_key = {r.key: r for r in refs}
    out: list[BlockRef] = []
    for ref in refs:
        pages = ref.pages
        if ref.kind == "memory_aid":  # no cite of its own: judged against the block it encodes
            target = by_key.get(str(ref.data["encodes"]))
            pages = target.pages if target else frozenset()
        out.append(BlockRef(ref.key, ref.section, ref.position, ref.data, pages))
    return out


def parse_sheet(raw: str) -> tuple[Sheet | None, list[Failure]]:
    """K1: the file as a `format_version` 1 sheet, or why it is not one."""
    try:
        return Sheet.model_validate_json(raw), []
    except ValidationError as exc:
        failures = [
            Failure(None, f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}") for e in exc.errors()
        ]
        return None, failures


# figures: 12, 1,00,000, 12.5, 10%, rupee amounts; dates 31.03.2025; lone single digits are skipped.
# A plain number may end in punctuation ("Ind AS 115, Revenue"); only a digit group after the
# comma ("1,00,000") makes it part of a larger figure.
FIG = re.compile(
    r"(?<![\w.])(?:₹\s?)?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)+"
    r"|(?<![\w.,])\d{2,}(?!\d|,\d)"
)
# Page text keeps the PDF's layout spacing ("Ind   AS   109"), so any run of spaces counts.
REF = re.compile(
    r"\b(?:para(?:graph)?s?\.?\s*\d+[A-Z]?(?:\.\d+)*|Ind\s+AS\s*\d+|AS\s*\d+"
    r"|section\s*\d+[A-Z]*|Schedule\s+[IVX]+)",
    re.I,
)


def norm_num(value: str) -> str:
    """Indian or Western grouping removed; 12.50 equals 12.5 (dates keep their dots)."""
    text = value.replace("₹", "").replace(",", "").replace(" ", "")
    if text.count(".") == 1:
        text = text.rstrip("0").rstrip(".")
    return text


def norm_ref(value: str) -> str:
    text = re.sub(r"\s+", " ", value.lower())
    text = re.sub(r"^paragraphs?|^paras?\.?", "para", text)
    return text.replace(" ", "")


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


# --------------------------------------------------------------------------- Temml


class TemmlUnavailable(Exception):
    """node, or the Temml in web/node_modules, can't be run."""


def render_tex(formulas: list[str]) -> list[dict[str, Any]]:
    """Render every formula in one `temml-check.mjs` call: `{ok, mathml | error}` each."""
    if not formulas:
        return []
    node = shutil.which("node")
    if node is None:
        raise TemmlUnavailable("node is not installed")
    run = subprocess.run(
        [node, str(TEMML_SCRIPT)],
        input=json.dumps(formulas),
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        results: list[dict[str, Any]] = json.loads(run.stdout)
    except json.JSONDecodeError as exc:
        raise TemmlUnavailable(
            f"temml-check failed (run `pnpm install` in web/): {run.stderr.strip()[:300]}"
        ) from exc
    if len(results) != len(formulas):
        raise TemmlUnavailable("temml-check returned the wrong number of results")
    return results


def formula_sources(data: dict[str, Any]) -> list[str]:
    return [data["tex"], *(w["symbol"] for w in data.get("where", []))]


# --------------------------------------------------------------------------- the checks


@dataclass
class Context:
    session: Session
    sheet: Sheet
    refs: list[BlockRef]
    scope: Scope | None
    pages: dict[tuple[int, int], str]  # cited pages' text
    verdicts: Verdicts | None

    def verdict(self, key: str) -> str | None:
        found = self.verdicts.blocks.get(key) if self.verdicts else None
        return found.verdict if found else None


def _k2(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    if ctx.scope is None:
        result.failures.append(
            Failure(None, f"concept {ctx.sheet.concept_id} is not a unit with pages")
        )
    documents = set(ctx.session.scalars(select(Document.id)))

    def check(where: str | None, cite: tuple[int, int]) -> None:
        document_id, page = cite
        if document_id not in documents:
            result.failures.append(
                Failure(where, f"cites document {document_id}, which does not exist")
            )
        elif cite not in ctx.pages:
            result.failures.append(
                Failure(where, f"cites page {page} of document {document_id}, which does not exist")
            )
        elif ctx.scope is not None and not ctx.scope.contains(document_id, page):
            result.failures.append(
                Failure(where, f"cites page {page} of document {document_id}, outside the unit")
            )

    for number, section in enumerate(ctx.sheet.sections, 1):
        for section_cite in section.cites:
            check(f"{number}", (section_cite.document_id, section_cite.page))
    for ref in ctx.refs:
        for block_cite in sorted(cite_set(ref.data)):
            check(ref.key, block_cite)
    result.status = "fail" if result.failures else "pass"
    return result


def _hook_grounds(ctx: Context, ref: BlockRef) -> tuple[set[str], list[str]]:
    """Figures the referenced exam items license: marks (and their sum), attempts, numbers."""
    ids = list(ref.data.get("exam_item_ids", []))
    if not ids:
        return set(), []
    rows = ctx.session.execute(
        select(Item.id, Item.number, ExamSlot.attempt, ExamSlot.number, ExamMark.marks)
        .select_from(ExamMark)
        .join(ExamSlot, ExamMark.slot_id == ExamSlot.id)
        .join(Item, ExamMark.item_id == Item.id)
        .where(Item.id.in_(ids))
    ).all()
    grounded: set[str] = set()
    total = 0.0
    for _item, number, attempt, slot, marks in rows:
        text = f"{attempt} {slot} {number}"
        if marks is not None:
            grounded.add(norm_num(str(marks)))
            total += float(marks)
            text += f" {marks}"
        grounded |= {norm_num(m) for m in FIG.findall(text)}
    grounded.add(norm_num(f"{total:g}"))
    found = {r[0] for r in rows}
    unknown = [f"exam item {i} has no exam marks" for i in ids if i not in found]
    return grounded, unknown


def _k3(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    nums: dict[tuple[int, int], set[str]] = {}
    refs_on: dict[tuple[int, int], set[str]] = {}
    for page, text in ctx.pages.items():
        nums[page] = {norm_num(m) for m in FIG.findall(text)}
        refs_on[page] = {norm_ref(m) for m in REF.findall(text)}
    for ref in ctx.refs:
        skip: frozenset[str] = frozenset()
        if ref.kind == "example" and ctx.verdict(ref.key) == "computed_ok":
            skip = frozenset({"steps", "answer"})
        body = " ".join(_strings(ref.data, skip))
        on_nums = set().union(*(nums.get(p, set()) for p in ref.pages)) if ref.pages else set()
        on_refs = set().union(*(refs_on.get(p, set()) for p in ref.pages)) if ref.pages else set()
        if ref.kind == "hook":
            extra, unknown = _hook_grounds(ctx, ref)
            on_nums |= extra
            result.notes += [f"{ref.key}: {u}" for u in unknown]
        missing_nums = sorted({f for f in FIG.findall(body) if norm_num(f) not in on_nums})
        missing_refs = sorted({r for r in REF.findall(body) if norm_ref(r) not in on_refs})
        if missing_nums:
            result.failures.append(
                Failure(ref.key, f"figures not on the cited pages: {', '.join(missing_nums)}")
            )
        if missing_refs:
            result.failures.append(
                Failure(ref.key, f"references not on the cited pages: {', '.join(missing_refs)}")
            )
    result.status = "fail" if result.failures else "pass"
    return result


def _k4(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    formulas = [r for r in ctx.refs if r.kind == "formula"]
    sources = [(r, s) for r in formulas for s in formula_sources(r.data)]
    try:
        rendered = render_tex([s for _, s in sources])
    except TemmlUnavailable as exc:
        result.failures.append(Failure(None, str(exc)))
        result.status = "fail"
        return result
    for (ref, tex), out in zip(sources, rendered, strict=True):
        if not out["ok"]:
            result.failures.append(
                Failure(ref.key, f"{tex[:60]!r} does not render: {out['error'].strip()}")
            )
    result.status = "fail" if result.failures else "pass"
    return result


def _topic_marks(ctx: Context, scope: Scope) -> dict[int, float]:
    """Exam marks under each topic (its own tag and anything below it)."""
    ids = [n.id for n in scope.nodes]
    per_node: dict[int, float] = {}
    for concept_id, marks in ctx.session.execute(
        select(ExamMark.concept_id, ExamMark.marks).where(ExamMark.concept_id.in_(ids))
    ):
        if concept_id is not None:
            per_node[concept_id] = per_node.get(concept_id, 0.0) + float(marks or 0)
    out: dict[int, float] = {}
    for topic in scope.topics:
        out[topic.id] = sum(
            per_node.get(n.id, 0.0)
            for n in scope.nodes
            if n.path == topic.path or n.path.startswith(f"{topic.path}/")
        )
    return out


def _k5(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    scope = ctx.scope
    if scope is None:
        result.status = "fail"
        result.failures.append(Failure(None, "no unit scope, so coverage can't be judged"))
        return result
    cited = {c for r in ctx.refs for c in cite_set(r.data)}
    omitted = {o.topic_id for o in ctx.sheet.omitted}
    topics = {t.id: t for t in scope.topics}
    for topic_id in sorted(omitted - topics.keys()):
        result.failures.append(
            Failure(None, f"omitted topic {topic_id} is not a topic of this unit")
        )
    marks = _topic_marks(ctx, scope)
    for topic in scope.topics:
        if topic.document_id is None or topic.page_start is None or topic.page_end is None:
            continue
        covered = any(
            d == topic.document_id and topic.page_start <= p <= topic.page_end for d, p in cited
        )
        if covered:
            continue
        label = f"topic {topic.id} {topic.title!r} (pages {topic.page_start}-{topic.page_end})"
        if marks[topic.id] > 0:
            result.failures.append(
                Failure(None, f"{label} has {marks[topic.id]:g} exam marks and no block cites it")
            )
        elif topic.id not in omitted:
            result.failures.append(Failure(None, f"{label} is neither covered nor omitted"))
    result.status = "fail" if result.failures else "pass"
    return result


def size_budget(scope: Scope) -> int:
    return min(max(CHARS_PER_PAGE * scope.pages, MIN_A4 * A4_CHARS), MAX_A4 * A4_CHARS)


def _k6(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    total = 0
    for ref in ctx.refs:
        chars = sum(len(s) for s in prose(ref.data))
        total += chars
        if chars > MAX_BLOCK_CHARS:
            result.failures.append(Failure(ref.key, f"{chars} characters, over {MAX_BLOCK_CHARS}"))
    allowed = size_budget(ctx.scope) if ctx.scope else MAX_A4 * A4_CHARS
    result.notes.append(f"{total} of {allowed} characters")
    if total > allowed:
        result.failures.append(Failure(None, f"{total} characters, over the budget of {allowed}"))
    result.status = "fail" if result.failures else "pass"
    return result


def _grams(words: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _k7(ctx: Context) -> CheckResult:
    result = CheckResult("pass")
    source_grams: dict[frozenset[tuple[int, int]], set[tuple[str, ...]]] = {}
    for ref in ctx.refs:
        if ref.pages not in source_grams:
            grams: set[tuple[str, ...]] = set()
            for page in sorted(ref.pages):
                grams |= _grams(_words(ctx.pages.get(page, "")), COPY_RUN)
            source_grams[ref.pages] = grams
        grams = source_grams[ref.pages]
        for text in prose(ref.data):
            words = _words(text)
            for i in range(len(words) - COPY_RUN + 1):
                if tuple(words[i : i + COPY_RUN]) in grams:
                    j = i + COPY_RUN
                    while j < len(words) and tuple(words[j - COPY_RUN + 1 : j + 1]) in grams:
                        j += 1
                    result.failures.append(
                        Failure(
                            ref.key,
                            f"{j - i} consecutive words are copied from the cited pages "
                            f"(from {' '.join(words[i : i + 5])} ...)",
                        )
                    )
                    break
    result.status = "fail" if result.failures else "pass"
    return result


# --------------------------------------------------------------------------- entry point


def run_checks(
    session: Session, raw: str, verdicts: Verdicts | None = None
) -> tuple[Report, Sheet | None]:
    """All of K1-K7 on the text of a sheet file; returns the report and the parsed sheet."""
    sheet, k1_failures = parse_sheet(raw)
    k1 = CheckResult("fail" if k1_failures else "pass", k1_failures)
    if sheet is None:
        skipped = {code: CheckResult("skipped") for code in CHECKS[1:]}
        return Report({"K1": k1, **skipped}), None

    refs = block_refs(sheet)
    concept = session.get(Concept, sheet.concept_id)
    scope: Scope | None = None
    if concept is not None:
        try:
            scope = concept_scope(session, concept)
        except BriefError:
            scope = None
    pages = _page_texts(session, {c for r in refs for c in r.pages} | _section_pages(sheet))
    ctx = Context(session, sheet, refs, scope, pages, verdicts)
    steps: dict[str, Callable[[Context], CheckResult]] = {
        "K2": _k2,
        "K3": _k3,
        "K4": _k4,
        "K5": _k5,
        "K6": _k6,
        "K7": _k7,
    }
    checks = {"K1": k1} | {code: step(ctx) for code, step in steps.items()}
    stats = {
        "blocks": len(refs),
        "source_pages": scope.pages if scope else None,
    }
    report = Report(checks, {r.key: r.kind for r in refs}, stats)
    return report, sheet


def _section_pages(sheet: Sheet) -> set[tuple[int, int]]:
    return {(c.document_id, c.page) for s in sheet.sections for c in s.cites}


def _page_texts(session: Session, pages: Iterable[tuple[int, int]]) -> dict[tuple[int, int], str]:
    return {key: row.text for key, row in page_rows(session, set(pages)).items()}
