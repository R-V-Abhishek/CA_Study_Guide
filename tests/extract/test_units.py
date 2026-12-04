import pytest

from castudy.extract.units import build_units
from castudy.testing.pages import docref


def test_every_document_lands_in_exactly_one_unit() -> None:
    docs = [
        docref(1, category="mtp", role="question", attempt="2026-11", part="S1", paper=4),
        docref(2, category="mtp", role="answer", attempt="2026-11", part="S1", paper=4),
        docref(3, category="mtp", role="corrigendum", attempt="2026-11", part="S1", paper=4),
        docref(4, category="suggested_answer", role="answer", attempt="2026-05", paper=4),
        docref(5, category="question_paper", role="question", attempt="2026-05", paper=4),
        docref(6, category="question_paper", role="question", attempt="2026-11", paper=4),
        docref(7, category="rtp", role="combined", attempt="2026-11", paper=2),
        docref(8, category="rtp", role="corrigendum", attempt="2026-11", paper=2),
        docref(9, category="rtp", role="combined", attempt="2026-11", paper=None, group_no=1),
        docref(
            10,
            category="suggested_answer",
            role="reference",
            attempt="2026-05",
            paper=None,
            group_no=2,
        ),
        docref(
            11, category="case_scenario", role="combined", paper=4, attempt=None, edition="2026-05"
        ),
        docref(
            12,
            category="case_scenario",
            role="corrigendum",
            paper=4,
            attempt=None,
            edition="2026-05",
        ),
        docref(
            13,
            category="study_material",
            role="reference",
            paper=4,
            attempt=None,
            edition="2027-05",
            part="M1/Ch3",
        ),
        docref(14, category="syllabus", role="reference", paper=None, attempt=None),
        docref(15, category="ibs_case_digest", role="reference", paper=6, attempt=None),
        docref(16, category="model_test_paper", role="combined", paper=None, group_no=1),
    ]
    units = build_units(docs)
    owner = {d.document_id: u.family for u in units for d in u.documents}
    assert sorted(owner) == list(range(1, 17))
    assert owner[1] == owner[2] == owner[3] == "mtp"
    assert owner[4] == owner[5] == "qp_sa"
    assert owner[6] == "deferred"  # D4: no SA yet
    assert owner[7] == owner[8] == "rtp"
    assert owner[9] == "group_compilation"
    assert owner[10] == "group_compilation"  # group-level SA, even when labelled reference
    assert owner[11] == owner[12] == "booklet"
    assert owner[13] == "study_material"
    assert owner[14] == "page_text"
    assert owner[15] == "ibs" and owner[16] == "model_test_paper"
    group = next(u for u in units if u.primary.document_id == 9)
    assert [d.document_id for d in group.related] == [7]
    mtp = next(u for u in units if u.family == "mtp")
    assert mtp.answer is not None and mtp.answer.document_id == 2
    assert [d.document_id for d in mtp.corrigenda] == [3]


def test_mtp_without_its_answer_file_is_unpaired() -> None:
    units = build_units([docref(1, category="mtp", role="question", part="S1")])
    assert [u.family for u in units] == ["unpaired"]


def test_unknown_category_is_an_error_not_a_silent_drop() -> None:
    with pytest.raises(ValueError, match="no unit"):
        build_units([docref(1, category="unknown_category")])
