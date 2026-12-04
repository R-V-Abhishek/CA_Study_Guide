"""B2 audit harness: seeded per-family samples for independent auditors, and agreement rates.

Auditors (Haiku) see only the rendered source pages and the extracted item, never the
extractor's code. They report per-field agreement; audits never change data. Packets and
verdicts live under data/audits/b2/ (ignored: they hold ICAI text and page images).

    uv run python scripts/b2_audit.py sample [--share 0.10] [--seed 2026] [--max-per-family N]
                                             [--redraw]
    uv run python scripts/b2_audit.py summarize

Once items carry verdicts, `sample` keeps that audited set and only rewrites its packets
(items deleted on re-extraction drop out): a re-draw over a changed population would
silently pick different items. `--redraw` draws afresh.
"""

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, aliased

from castudy.db.models import Document, Item, SourceItem
from castudy.extract.render import render_page
from castudy.settings import get_settings

ROOT = Path("data/audits/b2")
FIELDS = [
    "number",
    "kind",
    "question_text",
    "answer_text",
    "marks",
    "mcq_options",
    "mcq_key",
    "question_pages",
    "answer_pages",
]
FAMILY_OF = {
    "mtp": "mtp",
    "suggested_answer": "qp_sa",
    "rtp": "rtp",
    "case_scenario": "booklet",
    "ibs_case_digest": "ibs",
    "model_test_paper": "model_test_paper",
    "study_material": "study_material",
}
# Fields that are empty by contract on a parent item (its parts carry them).
PARENT_NA = {"marks", "answer_text", "answer_pages"}
MAX_PAGES = 4  # pages rendered per span; longer spans are cut and flagged


def _blob(root: Path, sha: str) -> Path:
    return root / sha[:2] / sha[2:4] / f"{sha}.pdf"


def audited_ids() -> dict[str, set[int]]:
    """Item ids per family that already carry a verdict."""
    found: dict[str, set[int]] = defaultdict(set)
    for verdict in ROOT.glob("*/*/verdict.json"):
        found[verdict.parent.parent.name].add(int(verdict.parent.name))
    return found


def sample(share: float, seed: int, max_per_family: int, redraw: bool) -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    answer_doc = aliased(Document)
    parent = aliased(Item)
    with Session(engine) as session:
        rows = session.execute(
            select(Item, Document, SourceItem, answer_doc.sha256, parent.number)
            .join(Document, Item.document_id == Document.id)
            .join(SourceItem, Document.source_item_id == SourceItem.id)
            .outerjoin(answer_doc, Item.answer_document_id == answer_doc.id)
            .outerjoin(parent, Item.parent_item_id == parent.id)
            .where(Item.kind != "case_scenario")  # audit leaves and MCQs; cases via children
            .order_by(Item.id)
        ).all()
    by_family: dict[str, list[tuple[object, ...]]] = defaultdict(list)
    for row in rows:
        by_family[FAMILY_OF.get(row[2].category, row[2].category)].append(tuple(row))
    with Session(engine) as session:
        parts: dict[int, list[str]] = defaultdict(list)
        for parent_id, number in session.execute(
            select(Item.parent_item_id, Item.number)
            .where(Item.parent_item_id.is_not(None))
            .order_by(Item.id)
        ):
            parts[parent_id].append(number)
    rng = random.Random(seed)
    ROOT.mkdir(parents=True, exist_ok=True)
    kept = {} if redraw else audited_ids()
    manifest = []
    for family, items in sorted(by_family.items()):
        k = min(max_per_family, max(5, round(len(items) * share)), len(items))
        picked = rng.sample(items, k)
        if kept.get(family):
            ids = {row[0].id for row in items}  # type: ignore[attr-defined]
            gone = sorted(kept[family] - ids)
            if gone:
                print(f"{family}: audited items deleted on re-extraction: {gone}")
            picked = [row for row in items if row[0].id in kept[family]]  # type: ignore[attr-defined]
        for item, doc, src, answer_sha, parent_number in picked:
            assert isinstance(item, Item) and isinstance(doc, Document)
            assert isinstance(src, SourceItem)
            folder = ROOT / family / str(item.id)
            folder.mkdir(parents=True, exist_ok=True)
            pages = []
            for sha, start, end, role in (
                (doc.sha256, item.page_start, item.page_end, "question"),
                (answer_sha or doc.sha256, item.answer_page_start, item.answer_page_end, "answer"),
            ):
                if start is None or end is None:
                    continue
                for page_no in range(start, min(end, start + MAX_PAGES - 1) + 1):
                    png = render_page(
                        _blob(settings.blob_root, str(sha)), str(sha), page_no, settings.cache_root
                    )
                    pages.append({"role": role, "page": page_no, "png": str(png.resolve())})
            packet = {
                "item_id": item.id,
                "family": family,
                "document": src.title,
                "paper": src.paper,
                "attempt": src.attempt or src.edition,
                "parent": parent_number,
                "number": item.number,
                "kind": item.kind,
                # A parent's marks and answer live on its parts (n/a on the parent itself).
                "parts": parts.get(item.id, []),
                "question_pages": f"{item.page_start}-{item.page_end}",
                "answer_pages": None
                if item.answer_page_start is None
                else f"{item.answer_page_start}-{item.answer_page_end}"
                + (" (separate answer file)" if answer_sha and answer_sha != doc.sha256 else ""),
                "marks": None if item.marks is None else str(item.marks),
                "question_text": item.question_text,
                "answer_text": item.answer_text,
                "mcq_options": item.mcq_options,
                "mcq_key": item.mcq_key,
                "status": item.status,
                "pages": pages,
            }
            (folder / "packet.json").write_text(json.dumps(packet, indent=1, ensure_ascii=False))
            manifest.append({"family": family, "item_id": item.id, "folder": str(folder)})
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    counts = Counter(m["family"] for m in manifest)
    print("sampled", dict(counts), "of", {f: len(v) for f, v in by_family.items()})


def summarize() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text())
    agree: dict[str, Counter[str]] = defaultdict(Counter)
    total: dict[str, Counter[str]] = defaultdict(Counter)
    disagreements = []
    missing = []
    for entry in manifest:
        verdict_path = Path(entry["folder"]) / "verdict.json"
        if not verdict_path.exists():
            missing.append(entry["item_id"])
            continue
        verdict = json.loads(verdict_path.read_text())
        packet = json.loads((Path(entry["folder"]) / "packet.json").read_text())
        for field in FIELDS:
            value = verdict.get("fields", {}).get(field)
            if value in (None, "n/a"):
                continue
            if packet.get("parts") and field in PARENT_NA and packet.get(field) is None:
                continue  # a parent's marks and answer live on its parts (contract)
            total[entry["family"]][field] += 1
            if value == "agree":
                agree[entry["family"]][field] += 1
            else:
                disagreements.append(
                    {
                        "family": entry["family"],
                        "item_id": entry["item_id"],
                        "field": field,
                        "verdict": value,
                        "note": verdict.get("notes", ""),
                    }
                )
    for family in sorted(total):
        rates = ", ".join(
            f"{f} {agree[family][f]}/{total[family][f]}" for f in FIELDS if total[family][f]
        )
        print(f"{family}: {rates}")
    print(f"missing verdicts: {len(missing)} {missing[:20]}")
    (ROOT / "disagreements.json").write_text(
        json.dumps(disagreements, indent=1, ensure_ascii=False)
    )
    print(f"disagreements: {len(disagreements)} -> {ROOT / 'disagreements.json'}")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    args = dict(zip(sys.argv[2::2], sys.argv[3::2], strict=False))
    if command == "sample":
        sample(
            float(args.get("--share", 0.10)),
            int(args.get("--seed", 2026)),
            int(args.get("--max-per-family", 1_000_000)),
            "--redraw" in sys.argv,
        )
    elif command == "summarize":
        summarize()
    else:
        sys.exit(__doc__)
