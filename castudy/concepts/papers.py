"""Per-paper facts the tree builder needs (lane A): titles and file classification.

Contents format is shared by every paper (S2), so quirks stay small: the paper titles, the P6
thin tree, and how a file's manifest `part` says what the file is.
"""

import re
from dataclasses import dataclass

PAPER_TITLES = {
    1: "Financial Reporting",
    2: "Advanced Financial Management",
    3: "Advanced Auditing, Assurance and Professional Ethics",
    4: "Direct Tax Laws & International Taxation",
    5: "Indirect Tax Laws",
    6: "Integrated Business Solutions",
}

# P6 thin tree (S7): chapter number, title, a phrase the syllabus text must contain (or None
# when the paper title is the evidence).
P6_CHAPTERS: tuple[tuple[int, str, str | None], ...] = (
    (1, "Corporate and Economic Laws", "corporate and economic laws"),
    (2, "Strategic Cost & Performance Management", "strategic cost"),
    (3, "Strategic Management", None),
)

_NOT_CONTENT = (
    ("crossword", "crossword"),
    ("annex", "annexure"),
    ("appendix", "appendix"),
    ("copyright", "copyright"),
    ("notifications", "notifications"),
)
_PRACTICE = re.compile(r"^practice-questions-(M\d+)$")
_CONTENT_PART = re.compile(r"^(?:M\d+/)?Ch\d+(?:/|$)")


@dataclass(frozen=True)
class FileKind:
    """What a file's `part` says it is: `content` (chapter/unit), or a reason string."""

    kind: str  # content | initial pages | practice | not content
    detail: str = ""  # practice: module; not content: the reason word

    def reason(self) -> str | None:
        if self.kind == "practice":
            return f"practice: {self.detail}"
        if self.kind in ("initial pages", "not content"):
            return f"not content: {self.detail}"
        return None


def classify_part(part: str | None) -> FileKind | None:
    """None when the part is not understood (the file stays unexplained)."""
    part = part or ""
    if part == "IP" or part.endswith("/IP"):
        return FileKind("initial pages", "initial pages")
    if _CONTENT_PART.match(part):
        return FileKind("content")
    if m := _PRACTICE.match(part):
        return FileKind("practice", m.group(1))
    tail = part.rsplit("/", 1)[-1].lower()
    for word, reason in _NOT_CONTENT:
        if tail.startswith(word):
            return FileKind("not content", reason)
    return None
