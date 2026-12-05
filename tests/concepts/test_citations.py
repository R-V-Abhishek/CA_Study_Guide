import pytest

from castudy.concepts.citations import citation_keys, item_act


@pytest.mark.parametrize(
    ("text", "paper", "expected"),
    [
        ("Apply Ind AS 115 and Ind AS-116 here", 1, {"INDAS:115", "INDAS:116"}),
        ("differences between Ind AS 2 and AS 2", 1, {"INDAS:2", "AS:2"}),
        ("Accounting Standard (AS) 19 Leases", 1, {"AS:19"}),
        ("as per SA 700 (Revised) and SAs 705 and 706", 3, {"SA:700", "SA:705", "SA:706"}),
        ("SQC 1 and SRE 2400 and SAE 3400", 3, {"SQC:1", "SRE:2400", "SAE:3400"}),
        ("USA 123 and ASSET 12", 3, set()),
    ],
)
def test_standards(text: str, paper: int, expected: set[str]) -> None:
    assert citation_keys(text, paper=paper) == expected


def test_section_takes_named_act() -> None:
    text = "Concept of supply [Section 7 of CGST Act] and section 5(5) of the IGST Act."
    assert citation_keys(text, paper=5) == {"GST:7", "IGST:5", "ACT:GST"}


def test_section_lists_and_subsections() -> None:
    assert citation_keys("under sections 16(4), 17 and 18", paper=5) >= {
        "GST:16",
        "GST:17",
        "GST:18",
    }


def test_customs_and_tariff() -> None:
    keys = citation_keys(
        "Section 28 of the Customs Act and section 3(7) of the Customs Tariff Act", paper=5
    )
    assert {"CUS:28", "CTA:3"} <= keys


def test_income_tax_act_is_part_of_the_key() -> None:
    assert "IT1961:80C" in citation_keys("deduction u/s 80C", paper=4, it_act="1961")
    assert "IT2025:393" in citation_keys("TDS under section 393", paper=4, it_act="2025")
    explicit = citation_keys("section 9 of the Income-tax Act, 1961", paper=4, it_act="2025")
    assert "IT1961:9" in explicit


def test_bare_sections_need_a_default_act() -> None:
    assert not {k for k in citation_keys("see section 12", paper=2) if ":" in k and "ACT" not in k}
    assert not citation_keys("see section 12", paper=6)
    assert citation_keys("section 135 of the Companies Act, 2013", paper=6) == {
        "CA2013:135",
        "ACT:CA2013",
    }


def test_rules() -> None:
    assert "GSTR:42" in citation_keys("rule 42 of the CGST Rules", paper=5)
    assert "ITR1961:11UA" in citation_keys("Rule 11UA", paper=4, it_act="1961")


def test_item_act() -> None:
    assert item_act("2026-11", None) == "1961"
    assert item_act(None, "2027-05") == "2025"
    assert item_act(None, None) == "2025"
    assert item_act("2026-05", None, "as per the Income-tax Act, 2025") == "2025"


def test_p5_customs_text_defaults_to_customs_act() -> None:
    assert "CUS:47" in citation_keys("Customs duty is payable under section 47", paper=5)
    assert "GST:47" in citation_keys("GST on supplies under section 47", paper=5)
