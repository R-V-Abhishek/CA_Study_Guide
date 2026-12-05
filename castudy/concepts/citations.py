"""Citation keys (B3 contract 3): one normaliser for the miner, the update parser and the tagger.

A reference in text becomes a typed key:

    INDAS:115  AS:19  SA:700  SQC:1  SQM:1  SRE:2400  SAE:3400  SRS:4400
    IT2025:393  IT1961:80C   Income-tax Act sections; the Act is part of the key (S3: the
                             May 2027 P4 edition renumbered every section)
    ITR2025:56  ITR1961:11UA Income-tax Rules
    GST:16  IGST:5  GSTR:42  CGST/IGST Acts and CGST Rules
    CUS:28  CTA:3            Customs Act, Customs Tariff Act
    CA2013:135               Companies Act, 2013
    ACT:FEMA  ACT:SEBI  ACT:IBC  ACT:CA2013  ACT:GST  ACT:CUS   statutes named without a section

Sub-sections and clauses are dropped (`section 16(4)` -> `GST:16`). A section without an Act
named next to it takes the paper's default Act: P4 the Income-tax Act (the item's Act), P5 the
CGST Act (the Customs Act when the text mentions Customs or FTP and not GST), P1/P3 the
Companies Act; P2 and P6 have no default, so bare sections there give no key.
"""

import re
from typing import Literal

ItAct = Literal["1961", "2025"]

_STANDARDS = (
    ("INDAS", re.compile(r"\bInd\s?-?AS\s?-?(\d{1,3})\b", re.I)),
    ("AS", re.compile(r"(?<![A-Za-z\-])(?<!Ind )(?<!Ind-)AS\s?-?(\d{1,2})(?!\d)")),
    ("AS", re.compile(r"Accounting\s+Standard\s*\(AS\)\s*-?\s*(\d{1,2})(?!\d)", re.I)),
    ("SA", re.compile(r"(?<![A-Za-z])SAs?\s?-?(\d{3})(?!\d)")),
    ("SQC", re.compile(r"(?<![A-Za-z])SQC\s?-?(\d)(?!\d)")),
    ("SQM", re.compile(r"(?<![A-Za-z])SQM\s?-?(\d)(?!\d)")),
    ("SRE", re.compile(r"(?<![A-Za-z])SREs?\s?-?(\d{4})(?!\d)")),
    ("SAE", re.compile(r"(?<![A-Za-z])SAEs?\s?-?(\d{4})(?!\d)")),
    ("SRS", re.compile(r"(?<![A-Za-z])SRSs?\s?-?(\d{4})(?!\d)")),
)
# "SAs 700 and 705" / "SA 700, 705 and 706": later numbers in the same list.
_SA_LIST = re.compile(r"(?<![A-Za-z])SAs?\s?(\d{3})((?:\s*(?:,|and|&)\s*\d{3}(?!\d))+)")

_NUM = r"\d{1,3}[A-Z]{0,4}(?:\s?\(\s?[0-9A-Za-z]{1,5}\s?\))*"
_SECTIONS = re.compile(
    rf"\b(?:[Ss]ections?|[Ss]ecs?\.?|u/s\.?)\s*({_NUM}(?:\s*(?:,|and|&|or|/|to)\s*{_NUM})*)"
)
_RULES = re.compile(rf"\b[Rr]ules?\s+({_NUM}(?:\s*(?:,|and|&|or|/)\s*{_NUM})*)")
_ONE = re.compile(r"(\d{1,3}[A-Z]{0,4})")

# Act named right after the section list ("... of the CGST Act"), most specific first.
_ACTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("IT2025", re.compile(r"Income[\s-]?tax\s+Act,?\s*2025", re.I)),
    ("IT1961", re.compile(r"Income[\s-]?tax\s+Act,?\s*1961", re.I)),
    ("IT", re.compile(r"Income[\s-]?tax\s+Act|\bIT\s?Act", re.I)),
    ("IGST", re.compile(r"\bIGST\s+Act|Integrated\s+Goods\s+and\s+Services\s+Tax\s+Act", re.I)),
    ("CTA", re.compile(r"Customs\s+Tariff\s+Act", re.I)),
    ("CUS", re.compile(r"Customs\s+Act", re.I)),
    (
        "GST",
        re.compile(r"\b(?:CGST|SGST|UTGST|GST)\s+Act|Central\s+Goods\s+and\s+Services", re.I),
    ),
    ("CA2013", re.compile(r"Companies\s+Act", re.I)),
    ("OTHER", re.compile(r"\b[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)*\s+Act\b|\bFEMA\b|\bSEBI\b")),
)
_RULE_ACTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ITR", re.compile(r"Income[\s-]?tax\s+Rules", re.I)),
    ("GSTR", re.compile(r"\b(?:CGST|GST)\s+Rules", re.I)),
    ("OTHER", re.compile(r"\b[A-Z][A-Za-z]+\s+Rules\b")),
)
_STATUTES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ACT:CA2013", re.compile(r"Companies\s+Act", re.I)),
    ("ACT:FEMA", re.compile(r"\bFEMA\b|Foreign\s+Exchange\s+Management\s+Act", re.I)),
    ("ACT:SEBI", re.compile(r"\bSEBI\b|Securities\s+and\s+Exchange\s+Board", re.I)),
    ("ACT:IBC", re.compile(r"\bIBC\b|Insolvency\s+and\s+Bankruptcy\s+Code", re.I)),
    ("ACT:GST", re.compile(r"\b(?:CGST|IGST|GST)\b")),
    ("ACT:CUS", re.compile(r"Customs\s+(?:Tariff\s+)?Act", re.I)),
    ("ACT:IT", re.compile(r"Income[\s-]?tax\s+Act", re.I)),
)
_WINDOW = 70  # characters after a section list in which an Act name binds to it


def item_act(attempt: str | None, edition: str | None, text: str = "") -> ItAct:
    """Which Income-tax Act an item is written under (S3).

    An explicit mention wins; otherwise attempts or editions before May 2027 are 1961 Act.
    """
    has_2025 = bool(_ACTS[0][1].search(text))
    has_1961 = bool(_ACTS[1][1].search(text))
    if has_2025 != has_1961:
        return "2025" if has_2025 else "1961"
    when = attempt or edition
    return "1961" if when is not None and when < "2027-05" else "2025"


def _act_after(text: str, end: int) -> str | None:
    window = text[end : end + _WINDOW]
    stop = re.search(r"[.;:\n]\s|\)\s*[,.;]", window)
    if stop:
        window = window[: stop.start() + 1]
    hits = [(m.start(), i, code) for i, (code, rx) in enumerate(_ACTS) if (m := rx.search(window))]
    return min(hits)[2] if hits else None


def _numbers(group: str) -> list[str]:
    cleaned = re.sub(r"\(\s?[0-9A-Za-z]{1,5}\s?\)", "", group)
    return [m.group(1).upper() for m in _ONE.finditer(cleaned)]


_CUSTOMS = re.compile(r"\bCustoms\b|\bFTP\b|Foreign\s+Trade", re.I)
_GST = re.compile(r"\b(?:CGST|IGST|SGST|GST)\b|Goods\s+and\s+Services\s+Tax", re.I)


def _default_act(paper: int | None, it_act: ItAct, text: str = "") -> str | None:
    if paper == 5 and _CUSTOMS.search(text) and not _GST.search(text):
        return "CUS"  # P5 Part II text: bare sections are Customs Act sections
    return {4: f"IT{it_act}", 5: "GST", 1: "CA2013", 3: "CA2013"}.get(paper or 0)


def citation_keys(text: str, *, paper: int | None, it_act: ItAct = "2025") -> set[str]:
    """Every citation key in `text` (see the module docstring)."""
    keys: set[str] = set()
    for kind, rx in _STANDARDS:
        for m in rx.finditer(text):
            keys.add(f"{kind}:{int(m.group(1))}")
    for m in _SA_LIST.finditer(text):
        keys.update(f"SA:{n}" for n in re.findall(r"\d{3}", m.group(2)))

    for m in _SECTIONS.finditer(text):
        act = _act_after(text, m.end()) or _default_act(paper, it_act, text)
        if act == "IT":  # "the Income-tax Act" without a year: the item's Act
            act = f"IT{it_act}"
        if act is None or act == "OTHER":
            continue
        keys.update(f"{act}:{n}" for n in _numbers(m.group(1)))

    for m in _RULES.finditer(text):
        window = text[m.end() : m.end() + _WINDOW]
        hits = [
            (h.start(), i, code)
            for i, (code, rx) in enumerate(_RULE_ACTS)
            if (h := rx.search(window))
        ]
        rule_act = min(hits)[2] if hits else {4: "ITR", 5: "GSTR"}.get(paper or 0)
        if rule_act is None or rule_act == "OTHER":
            continue
        prefix = f"ITR{it_act}" if rule_act == "ITR" else rule_act
        keys.update(f"{prefix}:{n}" for n in _numbers(m.group(1)))

    for key, rx in _STATUTES:
        if rx.search(text):
            keys.add(key)
    return keys


def key_family(key: str) -> str:
    """`IT2025:393` -> `IT2025`; `ACT:FEMA` -> `ACT`."""
    return key.split(":", 1)[0]
