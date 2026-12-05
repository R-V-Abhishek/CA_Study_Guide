"""Committed section table for the weightage (S5): numbers and chapter paths only.

Source: the "Final" section-weightage document (issued 26 October 2023, for May 2024 and later
exams). Its layout splits ranges across lines and columns, so section membership was read by hand
from the order of the syllabus rows and the position of each range; the ranges themselves are
verified against the document text by `weightages()` whenever the document is held.

Evidence and inferences (the document's row order is the only source for membership):
- Every paper's section midpoints sum to 100 (P1 12.5+7.5+20+17.5+12.5+15+7.5+7.5; P2
  11.5+25+25+22.5+12.5+3.5; P3 50+4.5+20.5+4.5+20.5; P4 42.5+25+32.5), which fits the grouping.
- A range is printed in the middle of the rows it covers, and for P1 and P2 in groups of equal
  size. P2 (15 chapters): I = 1-3, II = 4-6, III = 7-9, IV = 10-12, V = 13-14, VI = 15 (the P2
  section III range has no section numeral next to it in the text, which a regex misses).
- P3 section I runs from the first row to "11" (the rows of 8-11 are "basic and overview"
  chapters with no range of their own); II is "12 Digital Auditing"; III is 13-17; IV is 18;
  V is 19.
- P4 uses the top-level sections only (I 40%-45%, with nested 20%-23% and 20%-22% sub-ranges).
- P5 has two parts whose section percentages are of the part, not of the paper. The document
  heads them "PART-I-GOODS AND SERVICES TAX (80 MARKS)" and "PART-II-CUSTOMS & FTP (20 MARKS)", so
  paper % = part % x marks / 100 (`scale` 0.8 and 0.2). Part I midpoints 55+20+2.5+22.5 = 100,
  Part II 52.5+32.5+15 = 100, so the paper sums to 100. GST section III ("Administration;
  Assessment and Audit; Inspection...; Other provisions") is chapters 17, 18 and 24; electronic
  commerce (12) and import/export under GST (14) are not named in any row and are placed in I
  (procedures and levy). Customs: the FTP chapter (8) spans II and III rows and goes to III,
  where FTP's introduction and basic concepts sit.
"""

from typing import NamedTuple


class SectionRange(NamedTuple):
    low: float  # as printed, percent of the section's part
    high: float
    chapters: tuple[str, ...]
    scale: float = 1.0  # part's share of the paper (P5: 0.8 GST, 0.2 Customs)


# Expected marks for the P5 parts, checked against the document text.
P5_PART_MARKS = (("PART-I-GOODS AND SERVICES TAX", 80), ("PART-II-CUSTOMS & FTP", 20))


def _paths(prefix: str, *numbers: int) -> tuple[str, ...]:
    return tuple(f"{prefix}/C{n}" for n in numbers)


def _p1(module: int, *numbers: int) -> tuple[str, ...]:
    return _paths(f"P1/M{module}", *numbers)


WEIGHTAGE_MAP: dict[int, dict[str, SectionRange]] = {
    1: {
        "P1-I": SectionRange(10, 15, _p1(1, 1, 2, 3, 4)),
        "P1-II": SectionRange(5, 10, _p1(4, 9)),
        "P1-III": SectionRange(15, 25, _p1(2, 5) + _p1(3, 6, 7)),
        "P1-IV": SectionRange(15, 20, _p1(3, 8) + _p1(4, 10)),
        "P1-V": SectionRange(10, 15, _p1(4, 11)),
        "P1-VI": SectionRange(10, 20, _p1(5, 12, 13)),
        "P1-VII": SectionRange(5, 10, _p1(5, 14, 15)),
        "P1-VIII": SectionRange(5, 10, _p1(5, 16, 17)),
    },
    2: {
        "P2-I": SectionRange(8, 15, _paths("P2", 1, 2, 3)),
        "P2-II": SectionRange(20, 30, _paths("P2", 4, 5, 6)),
        "P2-III": SectionRange(20, 30, _paths("P2", 7, 8, 9)),
        "P2-IV": SectionRange(20, 25, _paths("P2", 10, 11, 12)),
        "P2-V": SectionRange(10, 15, _paths("P2", 13, 14)),
        "P2-VI": SectionRange(2, 5, _paths("P2", 15)),
    },
    3: {
        "P3-I": SectionRange(
            45, 55, _paths("P3/M1", 1, 2, 3, 4, 5, 6, 7) + _paths("P3/M2", 8, 9, 10, 11)
        ),
        "P3-II": SectionRange(3, 6, _paths("P3/M2", 12)),
        "P3-III": SectionRange(17, 24, _paths("P3/M2", 13, 14) + _paths("P3/M3", 15, 16, 17)),
        "P3-IV": SectionRange(3, 6, _paths("P3/M3", 18)),
        "P3-V": SectionRange(17, 24, _paths("P3/M3", 19)),
    },
    4: {
        "P4-I": SectionRange(
            40, 45, _paths("P4/M1", 1, 2, 3, 4, 5, 6, 7, 8) + _paths("P4/M2", 9, 10, 11, 12)
        ),
        "P4-II": SectionRange(20, 30, _paths("P4/M3", 13, 14, 15, 16, 17, 18, 19, 20)),
        "P4-III": SectionRange(30, 35, _paths("P4/M4", 21, 22, 23, 24, 25, 26, 27, 28)),
    },
    5: {
        "P5-GST-I": SectionRange(
            45,
            65,
            _paths("P5/M1", 1, 2, 3, 4, 5, 6)
            + _paths("P5/M2", 7, 8, 9, 10, 11, 12, 13)
            + _paths("P5/M3", 14),
            0.8,
        ),
        "P5-GST-II": SectionRange(10, 30, _paths("P5/M3", 15, 16, 20), 0.8),
        "P5-GST-III": SectionRange(0, 5, _paths("P5/M3", 17, 18, 24), 0.8),
        "P5-GST-IV": SectionRange(15, 30, _paths("P5/M3", 19, 21, 22, 23), 0.8),
        "P5-CUS-I": SectionRange(40, 65, _paths("P5/M4", 1, 2, 3, 4), 0.2),
        "P5-CUS-II": SectionRange(20, 45, _paths("P5/M4", 5, 6, 7), 0.2),
        "P5-CUS-III": SectionRange(10, 20, _paths("P5/M4", 8), 0.2),
    },
}
