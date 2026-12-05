"""B3 golden labels: seeded stratified sample and labelling packets (lane D).

    uv run python scripts/b3_label_sample.py [--out data/labels/b3]

Writes (all under data/, never committed: they quote ICAI text):
- chapters.md: every chapter path with its title, and unit paths for unit-split chapters
- packet-<family>.md: the sampled items with their text excerpts and keys

The sample is seeded (2026) and stratified: a quota per family, spread over papers in
proportion to their items with at least 5 per paper. Leaf items only (case scenarios are
represented by their children; their case text is shown as context).
"""

import argparse
import random
import re
from collections import defaultdict
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from castudy.concepts.models import path_from_part
from castudy.concepts.store import load_items
from castudy.db.models import Document, SourceItem
from castudy.settings import get_settings

QUOTAS = {
    "study_material": 60,
    "rtp": 70,
    "mtp": 70,
    "suggested_answer": 70,
    "case_scenario": 70,
    "ibs_case_digest": 60,
}
SEED = 2026


def excerpt(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit] + " …"


def chapter_list(session: Session) -> str:
    rows = session.execute(
        select(SourceItem.paper, SourceItem.part, SourceItem.title)
        .join(Document, Document.source_item_id == SourceItem.id)
        .where(SourceItem.category == "study_material")
        .order_by(SourceItem.paper, Document.id)
    ).all()
    lines = ["# Chapters (paths and titles; local only)", ""]
    for paper, part, title in rows:
        path = path_from_part(paper, part)
        if path:
            lines.append(f"- `{path}` {title}")
    lines += [
        "- `P6/C1` Corporate and Economic Laws (P6 syllabus; no study material)",
        "- `P6/C2` Strategic Cost & Performance Management (P6 syllabus; no study material)",
        "- `P6/C3` Strategic Management (P6 syllabus; no study material)",
        "",
        "A unit path (`…/C3/U1`) means the chapter is split into unit files; label the chapter",
        "(`…/C3`) and add the unit when the item clearly belongs to one.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("data/labels/b3"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    engine = create_engine(get_settings().database_url)
    with Session(engine) as session:
        items = load_items(session)
        (args.out / "chapters.md").write_text(chapter_list(session))
    engine.dispose()

    by_id = {item.item_id: item for item in items}
    parents = {item.parent_item_id for item in items if item.parent_item_id}
    rng = random.Random(SEED)
    for family, quota in QUOTAS.items():
        pool = [i for i in items if i.category == family and i.item_id not in parents]
        by_paper: dict[int, list[int]] = defaultdict(list)
        for item in pool:
            by_paper[item.paper or 0].append(item.item_id)
        total = len(pool)
        picks: list[int] = []
        for _paper, ids in sorted(by_paper.items()):
            want = max(5, round(quota * len(ids) / total))
            picks += rng.sample(sorted(ids), min(want, len(ids)))
        lines = [
            f"# Labelling packet: {family} ({len(picks)} items, seed {SEED})",
            "",
            "Each entry: `document` and `item` go into the label file verbatim.",
            "",
        ]
        for n, item_id in enumerate(sorted(picks), start=1):
            item = by_id[item_id]
            parent = by_id.get(item.parent_item_id) if item.parent_item_id else None
            lines += [
                f"## {n}. P{item.paper} {family} {item.kind} (attempt {item.attempt or '-'})",
                f"- document: `{item.document_sha256}`",
                f"- item: `{item.number}`",
                *([f"- part: `{item.part}`"] if item.part else []),
                *([f"- meta: {dict(item.meta)}"] if item.meta else []),
                *([f"- case context: {excerpt(parent.question_text, 700)}"] if parent else []),
                f"- question: {excerpt(item.question_text, 1400)}",
                *([f"- answer: {excerpt(item.answer_text, 700)}"] if item.answer_text else []),
                "",
            ]
        (args.out / f"packet-{family}.md").write_text("\n".join(lines))
        print(f"{family}: {len(picks)} items from {total}")


if __name__ == "__main__":
    main()
