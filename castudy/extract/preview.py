"""`caf2 preview`: run extractors on units and print what would be stored (no writes)."""

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from functools import partial
from pathlib import Path

from castudy.extract.checks import blocking_failures
from castudy.extract.models import ExtractionUnit
from castudy.extract.process import ProcessConfig, ProcessedUnit, process_unit
from castudy.extract.run import default_jobs


def _status(processed: ProcessedUnit, path: str) -> str:
    return "ATTN" if blocking_failures(processed.item_checks.get(path, [])) else "ok  "


def describe(processed: ProcessedUnit) -> str:
    unit, result = processed.unit, processed.result
    lines = [
        f"{unit.key} [{unit.family}] {unit.primary.title[:70]}",
        f"  outcome {processed.outcome}: {processed.note or ''}",
    ]
    for check in processed.unit_checks:
        if not check.ok:
            lines.append(f"  doc check {check.severity} {check.name}: {check.detail}")
    for path, item in result.walk():
        joined = "/".join(path)
        depth = "  " * len(path)
        answer = (
            f" a:{item.answer.doc}:{item.answer.start}-{item.answer.end}" if item.answer else ""
        )
        key = f" key={item.mcq_key}" if item.kind == "mcq" else ""
        head = " ".join(item.question_text.split())[:60]
        lines.append(
            f"{_status(processed, joined)}{depth}{item.number} {item.kind} "
            f"q:{item.question.start}-{item.question.end}{answer} marks={item.marks}{key} | {head}"
        )
        for check in processed.item_checks.get(joined, []):
            if not check.ok:
                lines.append(f"      {depth}{check.severity} {check.name}: {check.detail}")
    return "\n".join(lines) + "\n"


def summary(processed: list[ProcessedUnit]) -> str:
    outcomes: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    items = attention = 0
    lines = []
    for p in sorted(processed, key=lambda p: p.unit.key):
        walk = p.result.walk()
        bad = [path for path, _ in walk if blocking_failures(p.item_checks.get("/".join(path), []))]
        for checks in p.item_checks.values():
            for check in blocking_failures(checks):
                reasons[check.name] += 1
        for check in blocking_failures(p.unit_checks):
            reasons[f"doc:{check.name}"] += 1
        outcomes[p.outcome] += 1
        items += len(walk)
        attention += len(bad)
        u = p.unit
        lines.append(
            f"{p.outcome:9} {u.key:28} P{u.primary.paper} {u.primary.attempt or u.primary.edition}"
            f" {u.primary.part or ''} items={len(walk)} attn={len(bad)} | {(p.note or '')[:110]}"
        )
    head = [
        f"{len(processed)} units: " + ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items())),
        f"items {items}, attention {attention}; blocking reasons: "
        + ", ".join(f"{k} {v}" for k, v in reasons.most_common()),
    ]
    return "\n".join(head + lines) + "\n"


def preview_units(
    units: list[ExtractionUnit],
    config: ProcessConfig,
    *,
    jobs: int | None = None,
    detail: bool = False,
    out: Path | None = None,
) -> str:
    jobs = jobs or default_jobs()
    work = partial(process_unit, config=config)
    with ProcessPoolExecutor(jobs) if jobs > 1 and len(units) > 1 else nullcontext() as pool:
        processed = list(pool.map(work, units) if pool else map(work, units))
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                [
                    {
                        "unit": p.unit.model_dump(mode="json"),
                        "outcome": p.outcome,
                        "note": p.note,
                        "result": p.result.model_dump(mode="json"),
                        "item_checks": {
                            k: [c.model_dump() for c in v] for k, v in p.item_checks.items()
                        },
                        "unit_checks": [c.model_dump() for c in p.unit_checks],
                    }
                    for p in processed
                ],
                ensure_ascii=False,
                indent=1,
            )
        )
    if detail:
        return "".join(describe(p) for p in processed)
    return summary(processed)
