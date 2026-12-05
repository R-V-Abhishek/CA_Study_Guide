"""Golden labels (B3 contract 6): committed chapter labels for regression and metrics.

`tests/golden_labels/<family>.json` holds ids and paths only, never item text or titles:

    {"family": "rtp",
     "guideline": "docs/stages/B3-labelling.md",
     "labels": [{"document": "<sha256>", "item": "CS 2/MCQ 3",
                 "chapters": ["P3/M1/C7"], "unit": null, "reason": "SA 700 opinion"}]}

`chapters` lists every acceptable chapter (several for items that span chapters; the first is
the expected primary). An empty list marks an item the labeller could not decide: it keeps a
reason and is left out of precision and coverage.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from castudy.concepts.models import PATH_RE, chapter_of

GOLDEN_LABELS = Path(__file__).resolve().parents[2] / "tests" / "golden_labels"
FAMILIES = (
    "study_material",
    "rtp",
    "mtp",
    "suggested_answer",
    "case_scenario",
    "ibs_case_digest",
)


@dataclass(frozen=True)
class GoldenLabel:
    family: str
    document: str
    item: str
    chapters: tuple[str, ...]
    unit: str | None
    reason: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.document, self.item)

    @property
    def decided(self) -> bool:
        return bool(self.chapters)


def load_labels(root: Path = GOLDEN_LABELS) -> list[GoldenLabel]:
    labels: list[GoldenLabel] = []
    for path in sorted(root.glob("*.json")):
        data = json.loads(path.read_text())
        family = data["family"]
        if family not in FAMILIES or path.stem != family:
            raise ValueError(f"{path.name}: family {family!r} does not match a known family")
        for raw in data["labels"]:
            labels.append(
                GoldenLabel(
                    family=family,
                    document=raw["document"],
                    item=raw["item"],
                    chapters=tuple(raw["chapters"]),
                    unit=raw.get("unit"),
                    reason=raw.get("reason", ""),
                )
            )
    return labels


def validate(labels: list[GoldenLabel], known_paths: set[str] | None = None) -> list[str]:
    """Structural problems: bad paths, duplicates, undecided labels without a reason."""
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    for label in labels:
        where = f"{label.family} {label.document[:12]} {label.item}"
        if label.key in seen:
            problems.append(f"{where}: duplicate")
        seen.add(label.key)
        if len(label.document) != 64:
            problems.append(f"{where}: document is not a sha256")
        if not label.decided and not label.reason:
            problems.append(f"{where}: undecided label without a reason")
        for path in (*label.chapters, *([label.unit] if label.unit else [])):
            if not PATH_RE.match(path):
                problems.append(f"{where}: malformed path {path}")
            elif known_paths is not None and path not in known_paths:
                problems.append(f"{where}: unknown concept {path}")
        if any(chapter_of(path) != path for path in label.chapters):
            problems.append(f"{where}: chapters must be chapter paths")
        if label.unit and chapter_of(label.unit) not in label.chapters:
            problems.append(f"{where}: unit {label.unit} is outside its chapters")
    return problems
