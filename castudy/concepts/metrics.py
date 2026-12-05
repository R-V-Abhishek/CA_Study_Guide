"""Tagging metrics against the golden labels (B3 contract 5).

For each decided golden label, the item's **primary** automatic tag is judged at chapter level:
correct when its chapter is one of the label's chapters. Unit level is judged only where both
the label and the tag name a unit.

- precision = correct / items with an automatic primary tag
- coverage  = items with an automatic primary tag / decided labels

Reported overall, per family, per method (of the primary tag) and per family x method.
Leftover counts per family come from the whole run, not from the labels.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from castudy.concepts.golden import GoldenLabel
from castudy.concepts.models import Tag, chapter_of, unit_of


@dataclass
class Cell:
    labelled: int = 0
    tagged: int = 0
    correct: int = 0

    @property
    def precision(self) -> float | None:
        return round(self.correct / self.tagged, 4) if self.tagged else None

    @property
    def coverage(self) -> float | None:
        return round(self.tagged / self.labelled, 4) if self.labelled else None

    def as_json(self) -> dict[str, float | int | None]:
        return {
            "labelled": self.labelled,
            "tagged": self.tagged,
            "correct": self.correct,
            "precision": self.precision,
            "coverage": self.coverage,
        }


@dataclass
class Metrics:
    overall: Cell = field(default_factory=Cell)
    family: dict[str, Cell] = field(default_factory=dict)
    method: dict[str, Cell] = field(default_factory=dict)
    family_method: dict[str, Cell] = field(default_factory=dict)
    unit: Cell = field(default_factory=Cell)
    missing: int = 0  # labels whose item is not in the database (re-extracted or removed)
    misses: list[str] = field(default_factory=list)  # "family doc item: got X, want Y"
    leftover: dict[str, int] = field(default_factory=dict)

    def as_json(self) -> dict[str, object]:
        return {
            "overall": self.overall.as_json(),
            "family": {k: v.as_json() for k, v in sorted(self.family.items())},
            "method": {k: v.as_json() for k, v in sorted(self.method.items())},
            "family_method": {k: v.as_json() for k, v in sorted(self.family_method.items())},
            "unit": self.unit.as_json(),
            "missing": self.missing,
            "misses": self.misses,
            "leftover": dict(sorted(self.leftover.items())),
        }


def compute(
    labels: Iterable[GoldenLabel],
    tags: Mapping[tuple[str, str], tuple[Tag, ...]],
    present: set[tuple[str, str]],
    leftover: Counter[str] | None = None,
) -> Metrics:
    """`tags` maps (document sha256, item chain) -> that item's tags; `present` holds every
    published item key, so labels for vanished items are counted as missing."""
    metrics = Metrics(leftover=dict(leftover or {}))
    for label in labels:
        if not label.decided:
            continue
        if label.key not in present:
            metrics.missing += 1
            continue
        automatic = [t for t in tags.get(label.key, ()) if t.method != "manual"]
        primary = next((t for t in automatic if t.primary), None)
        method = primary.method if primary else "none"
        cells = [
            metrics.overall,
            metrics.family.setdefault(label.family, Cell()),
            metrics.method.setdefault(method, Cell()),
            metrics.family_method.setdefault(f"{label.family}/{method}", Cell()),
        ]
        for cell in cells:
            cell.labelled += 1
        if primary is None:
            continue
        ok = chapter_of(primary.path) in label.chapters
        for cell in cells:
            cell.tagged += 1
            cell.correct += ok
        if not ok:
            metrics.misses.append(
                f"{label.family} {label.document[:12]} {label.item}: got {primary.path}"
                f" ({primary.method}), want {'|'.join(label.chapters)}"
            )
        if label.unit and (tag_unit := unit_of(primary.path)):
            metrics.unit.labelled += 1
            metrics.unit.tagged += 1
            metrics.unit.correct += tag_unit == label.unit
    return metrics


def render(metrics: Metrics) -> str:
    def row(name: str, cell: Cell) -> str:
        p = "—" if cell.precision is None else f"{cell.precision:.3f}"
        c = "—" if cell.coverage is None else f"{cell.coverage:.3f}"
        return f"  {name:<34} {cell.labelled:>5} {cell.tagged:>6} {p:>9} {c:>9}\n"

    out = f"  {'golden labels':<34} {'n':>5} {'tagged':>6} {'precision':>9} {'coverage':>9}\n"
    out += row("overall", metrics.overall)
    for name, cell in sorted(metrics.family.items()):
        out += row(name, cell)
    for name, cell in sorted(metrics.method.items()):
        out += row(f"method {name}", cell)
    if metrics.unit.labelled:
        out += row("unit level", metrics.unit)
    if metrics.missing:
        out += f"  {metrics.missing} labels point at items no longer present\n"
    if metrics.leftover:
        out += "  leftover: " + ", ".join(f"{k} {v}" for k, v in sorted(metrics.leftover.items()))
        out += "\n"
    return out
