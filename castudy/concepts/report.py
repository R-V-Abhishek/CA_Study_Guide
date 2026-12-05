"""Concepts and tagging section of `caf2 status`."""

from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from castudy.concepts.store import tag_counts


def concepts_summary(session: Session) -> dict[str, Any]:
    counts = tag_counts(session)
    concepts: dict[str, dict[str, int]] = defaultdict(dict)
    for paper, kind, n in counts["concepts"]:
        concepts[f"P{paper}"][kind] = n
    status: dict[str, dict[str, int]] = defaultdict(dict)
    for category, tag_status, n in counts["status"]:
        status[category][tag_status or "not tagged"] = n
    methods: dict[str, dict[str, int]] = defaultdict(dict)
    for category, method, n in counts["methods"]:
        methods[category][method] = n
    return {"concepts": dict(concepts), "tag_status": dict(status), "primary_method": dict(methods)}


def render_concepts(summary: dict[str, Any]) -> str:
    lines = ["", "Concepts (per paper and kind):"]
    for paper, kinds in sorted(summary["concepts"].items()):
        lines.append(f"  {paper:22} " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())))
    lines.append("Tagging (published items; primary tag method):")
    for category, counts in sorted(summary["tag_status"].items()):
        methods = summary["primary_method"].get(category, {})
        lines.append(
            f"  {category:22} "
            + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
            + ("; " + ", ".join(f"{k} {v}" for k, v in sorted(methods.items())) if methods else "")
        )
    return "\n".join(lines) + "\n"
