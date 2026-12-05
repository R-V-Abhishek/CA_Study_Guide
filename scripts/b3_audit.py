"""B3 audit harness: a blind, seeded sample of automatic tags and of D6 outdated flags.

Auditors (Haiku) never see the tagger's code or which answer is the tagger's: each tag item
shows the tagged chapter and a rival (the lexical runner-up, else the next citation candidate,
else a seeded chapter of the same paper) shuffled as A and B, against an uncapped chapter
contents reference. Outdated packets show the flag's evidence and the item text. Packets and
verdicts live under data/audits/b3/ (ignored: they hold ICAI text).

    uv run python scripts/b3_audit.py sample [--share 0.10] [--seed 2026] [--size 30]
    uv run python scripts/b3_audit.py summarize

Population: primary tags by `citation` or `lexical` on non-study-material items (study
material is tagged by source and measured on the golden labels). Verdict files are
data/audits/b3/verdicts-<packet>.json: {"<n>": {"answer": "A|B|BOTH|NEITHER", "path": "...",
"note": "..."}} for tags and {"<n>": {"supported": true|false, "note": "..."}} for flags.
"""

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Annotated, Any

import typer
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from castudy.concepts import store
from castudy.concepts.models import TagItem, chapter_of, paper_of
from castudy.concepts.run import load_trees
from castudy.concepts.updates import parse_updates
from castudy.db.models import Concept, Item
from castudy.settings import get_settings

ROOT = Path("data/audits/b3")
PER_PACKET = 120
app = typer.Typer(add_completion=False)


def _ex(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + " …"


def _body(item: TagItem, by_id: dict[int, TagItem]) -> list[str]:
    out = [f"- paper: P{item.paper}, family {item.category}, item {item.number}"]
    parent = by_id.get(item.parent_item_id) if item.parent_item_id else None
    if parent:
        out.append(f"- case context: {_ex(parent.question_text, 1200)}")
    out.append(f"- question: {_ex(item.question_text, 1500)}")
    if item.answer_text:
        out.append(f"- answer: {_ex(item.answer_text, 1000)}")
    return out


def _reference(rows: list[tuple[str, str, str]]) -> str:
    lines = ["# Chapter contents (every unit and topic, uncapped)", ""]
    kids: dict[str, list[str]] = defaultdict(list)
    for path, title, kind in rows:
        chapter = chapter_of(path)
        if chapter and kind in ("unit", "topic"):
            kids[chapter].append(("UNIT " if kind == "unit" else "") + title)
    for path, title, kind in rows:
        if kind == "chapter":
            lines.append(f"## `{path}` {title}")
            lines.append("; ".join(kids[path]) or "(no units or topics)")
            lines.append("")
    return "\n".join(lines)


@app.command()
def sample(
    share: Annotated[float, typer.Option()] = 0.10,
    seed: Annotated[int, typer.Option()] = 2026,
    size: Annotated[int, typer.Option(help="outdated flags sampled per reason")] = 30,
) -> None:
    engine = create_engine(get_settings().database_url)
    with Session(engine) as session:
        items = store.load_items(session)
        tags = store.load_tags(session, items)
        rows = [
            (p, t, k)
            for p, t, k in session.execute(
                select(Concept.path, Concept.title, Concept.kind).order_by(Concept.path)
            )
        ]
        flagged = dict(
            session.execute(select(Item.id, Item.outdated_reason).where(Item.outdated)).all()
        )
        trees = load_trees(session)
        blocks = parse_updates(
            store.load_files(session, ["statutory_update", "judicial_update"]), trees
        )
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "chapters.md").write_text(_reference(rows) + "\n")
    titles = {p: t for p, t, _ in rows}
    chapters_by_paper: dict[int, list[str]] = defaultdict(list)
    for path, _, kind in rows:
        if kind == "chapter":
            chapters_by_paper[paper_of(path)].append(path)
    by_id = {i.item_id: i for i in items}
    rng = random.Random(seed)

    population: dict[str, list[tuple[TagItem, Any]]] = defaultdict(list)
    for item in items:
        if item.category == "study_material":
            continue
        primary = [t for t in tags.get((item.document_sha256, item.number), ()) if t.primary]
        if primary and primary[0].method in ("citation", "lexical"):
            population[item.category].append((item, primary[0]))
    key: dict[str, dict[str, Any]] = {}
    packets: dict[str, list[str]] = {}
    n = 0
    for family in sorted(population):
        pool = sorted(population[family], key=lambda p: p[0].item_id)
        picked = sorted(rng.sample(pool, round(len(pool) * share)), key=lambda p: p[0].item_id)
        for chunk_no in range(0, len(picked), PER_PACKET):
            name = f"tags-{family}-{chunk_no // PER_PACKET + 1}"
            lines = [
                f"# Tag audit: {family}",
                "",
                "For each item decide which chapter teaches what the item tests, using",
                "chapters.md for each chapter's units and topics. Answer A, B, BOTH (equally),",
                "or NEITHER with the right chapter path.",
                "",
            ]
            for item, tag in picked[chunk_no : chunk_no + PER_PACKET]:
                n += 1
                got = chapter_of(tag.path)
                assert got is not None
                ranked = [p for p, _ in tag.evidence.get("top", []) if p != got]
                ranked += [c for c in tag.evidence.get("citation_chapters", []) if c != got]
                rivals = [c for c in chapters_by_paper[paper_of(got)] if c != got]
                rival = ranked[0] if ranked else rng.choice(rivals)
                pair = [("tagger", got), ("rival", rival)]
                rng.shuffle(pair)
                key[str(n)] = {
                    "packet": name,
                    "family": family,
                    "item_id": item.item_id,
                    "method": tag.method,
                    "path": tag.path,
                    "A": pair[0],
                    "B": pair[1],
                }
                lines += [f"## {n}", *_body(item, by_id)]
                for ab, (_, chapter) in zip("AB", pair, strict=True):
                    lines.append(f"- {ab}: `{chapter}` {titles[chapter]}")
                lines.append("")
            packets[name] = lines

    heading: dict[tuple[str, str], str] = {}
    for b in blocks:
        heading.setdefault((b.document_sha256[:12], str(b.page_start)), b.title)
    by_reason: dict[str, list[int]] = defaultdict(list)
    for item_id, reason in sorted(flagged.items()):
        by_reason["amended" if "amended:" in reason else "repealed_act"].append(item_id)
    lines = [
        "# Outdated-flag check",
        "",
        "Each item carries a deterministic 'may be outdated' flag. Check the evidence against",
        "the item text: does the item really cite the stated provision (or name the",
        "Income-tax Act, 1961), and for 'amended', is the quoted update heading about that",
        "provision? Answer supported true/false with a short note.",
        "",
    ]
    for reason_code, ids in sorted(by_reason.items()):
        for item_id in sorted(rng.sample(ids, min(size, len(ids)))):
            n += 1
            item, reason = by_id[item_id], flagged[item_id]
            key[str(n)] = {"packet": "outdated", "item_id": item_id, "reason": reason_code}
            lines += [f"## {n}", f"- flag: {reason}"]
            for sha, page in re.findall(r"\b([0-9a-f]{12}) p(\d+)\)", reason)[:2]:
                title = heading.get((sha, page), "?")
                lines.append(f"- update heading ({sha} p{page}): {_ex(title, 300)}")
            lines += [*_body(item, by_id), ""]
    packets["outdated"] = lines
    for name, body in packets.items():
        (ROOT / f"packet-{name}.md").write_text("\n".join(body) + "\n")
    (ROOT / "key.json").write_text(json.dumps(key, indent=1) + "\n")
    sizes = Counter(v["packet"] for v in key.values())
    print(json.dumps(dict(sorted(sizes.items())), indent=1))
    print("population", {f: len(p) for f, p in sorted(population.items())})


@app.command()
def summarize() -> None:
    key = json.loads((ROOT / "key.json").read_text())
    verdicts: dict[str, dict[str, Any]] = {}
    for path in sorted(ROOT.glob("verdicts-*.json")):
        verdicts.update(json.loads(path.read_text()))
    cells: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    disagreements = []
    for n, entry in key.items():
        verdict = verdicts.get(n)
        if verdict is None:
            cells[entry["packet"], "-"]["missing"] += 1
            continue
        if entry["packet"] == "outdated":
            cells["outdated", entry["reason"]]["supported" if verdict["supported"] else "no"] += 1
            if not verdict["supported"]:
                disagreements.append((n, entry, verdict))
            continue
        answer = verdict["answer"].upper()
        side = {"A": entry["A"][0], "B": entry["B"][0]}.get(answer, answer.lower())
        ok = side in ("tagger", "both")
        cells[entry["family"], entry["method"]]["agree" if ok else "disagree"] += 1
        if not ok:
            disagreements.append((n, entry, verdict))
    for (group, sub), counts in sorted(cells.items()):
        print(f"{group:20s} {sub:12s} {dict(counts)}")
    (ROOT / "disagreements.json").write_text(
        json.dumps([{"n": n, **e, "verdict": v} for n, e, v in disagreements], indent=1) + "\n"
    )
    print("disagreements", len(disagreements))


if __name__ == "__main__":
    app()
