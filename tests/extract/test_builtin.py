from castudy.extract.families.builtin import group_compilation
from castudy.extract.models import ExtractionUnit
from castudy.testing.pages import docref, page

WORDS = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi"


def _text(seed: int, n: int = 60) -> str:
    words = WORDS.split()
    return " ".join(f"{words[(i * seed) % len(words)]}{(i * 7 + seed) % 13}" for i in range(n))


def _unit() -> ExtractionUnit:
    related = tuple(docref(i, paper=i, attempt="2026-11") for i in (1, 2, 3))
    group = docref(9, paper=None, group_no=1, attempt="2026-11")
    return ExtractionUnit(key="rtp/9", family="group_compilation", primary=group, related=related)


def test_group_file_containing_all_papers_is_a_duplicate() -> None:
    papers = {f"related:{i}": [page(1, _text(i + 3))] for i in range(3)}
    group = [page(1, "Contents\n" + "\n".join(_text(i + 3) for i in range(3)))]
    result = group_compilation(_unit(), {"primary": group, **papers})
    assert result.outcome == "excluded" and result.note is not None
    assert result.note.startswith("duplicate of per-paper files (P1 1.0, P2 1.0, P3 1.0;")


def test_group_file_without_paper_content_is_page_text() -> None:
    papers = {f"related:{i}": [page(1, _text(i + 3))] for i in range(3)}
    result = group_compilation(_unit(), {"primary": [page(1, _text(11))], **papers})
    assert result.outcome == "excluded" and "no per-paper content" in (result.note or "")


def test_partial_group_file_needs_attention() -> None:
    papers = {f"related:{i}": [page(1, _text(i + 3))] for i in range(3)}
    mixed = [page(1, _text(3)), page(2, _text(11))]  # half paper text, half unknown
    result = group_compilation(_unit(), {"primary": mixed, **papers})
    assert result.outcome == "attention"


def test_group_file_contained_in_a_paper_is_a_duplicate() -> None:
    papers = {f"related:{i}": [page(1, _text(i + 3))] for i in range(3)}
    papers["related:2"] = [page(1, _text(5) + " " + _text(17)), page(2, _text(11))]
    result = group_compilation(_unit(), {"primary": [page(1, _text(11))], **papers})
    assert result.outcome == "excluded"
    assert (result.note or "").startswith("text contained in the per-paper files")
