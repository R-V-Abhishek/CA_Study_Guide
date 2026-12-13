"""A1 lane B: shingle links between exam questions and practice items (synthetic text only)."""

from itertools import count

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.analysis.common import LINK_METHOD
from castudy.analysis.links import jaccard, rebuild_links, shingles
from castudy.db.models import Document, Item, ItemLink, SourceItem

_ids = count(1)


def words(seed: int, n: int = 60) -> list[str]:
    """`n` letter-only pseudo-words, unique per (seed, position)."""

    def word(k: int) -> str:
        out = ""
        for _ in range(4):
            out += chr(97 + k % 26)
            k //= 26
        return out

    return [word(seed * 1000 + i) for i in range(n)]


def blend(seed: int, other: int, keep: int, n: int = 60) -> str:
    """The first `keep` words of text `seed`, then words of text `other`."""
    return " ".join(words(seed, n)[:keep] + words(other, n)[keep:])


def make_doc(session: Session, category: str, paper: int, attempt: str | None) -> int:
    n = next(_ids)
    source = SourceItem(
        url=f"https://example.test/{n}.pdf",
        listing_url="https://example.test/",
        category=category,
        title=f"doc {n}",
        paper=paper,
        attempt=attempt,
        status="downloaded",
        sha256=f"{n:064x}",
        role="answer" if category == "suggested_answer" else "combined",
    )
    session.add(source)
    session.flush()
    doc = Document(
        sha256=f"{n:064x}",
        source_item_id=source.id,
        page_count=3,
        byte_size=10,
        extract_status="ok",
    )
    session.add(doc)
    session.flush()
    return doc.id


def make_item(
    session: Session,
    document: int,
    text: str,
    *,
    parent: int | None = None,
    status: str = "published",
) -> int:
    n = next(_ids)
    item = Item(
        document_id=document,
        parent_item_id=parent,
        kind="question",
        number=str(n),
        ordinal=n,
        page_start=1,
        page_end=1,
        question_text=text,
        status=status,
    )
    session.add(item)
    session.flush()
    return item.id


def links(session: Session) -> dict[tuple[int, int], tuple[str, float]]:
    rows = session.execute(select(ItemLink)).scalars()
    return {(r.item_id, r.other_item_id): (r.kind, r.score) for r in rows}


def test_numbers_are_masked_and_words_matter() -> None:
    a = shingles("Pay 1,500 rupees to Mr Rao on 12 April if the price is 40 percent")
    b = shingles("Pay 9 rupees to Mr Rao on 3 April if the price is 7 percent")
    assert a == b
    assert jaccard(a, shingles("completely different words in this sentence here")) == 0.0
    assert shingles("") == frozenset()
    assert len(shingles("one two three")) == 1  # shorter than a shingle: one shingle


def test_kinds_by_threshold(engine: Engine) -> None:
    with Session(engine) as s:
        exam_doc = make_doc(s, "suggested_answer", 1, "2025-05")
        rtp = make_doc(s, "rtp", 1, "2025-05")
        exam = make_item(s, exam_doc, " ".join(words(1)))
        strong = make_item(s, rtp, blend(1, 2, 40))  # Jaccard 0.47
        weak = make_item(s, rtp, blend(1, 3, 20))  # Jaccard 0.17
        none = make_item(s, rtp, blend(1, 4, 10))  # 0.06: no link
        summary = rebuild_links(s, frozenset({1}))
        found = links(s)
        assert found[strong, exam][0] == "asked_in_exam"
        assert 0.4 < found[strong, exam][1] < 0.5
        assert found[weak, exam][0] == "similar"
        assert 0.15 <= found[weak, exam][1] < 0.3
        assert all(none != key[0] for key in found)
        assert summary[1].asked_in_exam == 1
        assert summary[1].similar == 1
        assert summary[1].repeat_of == 0
        assert s.get_one(ItemLink, (strong, exam)).method == LINK_METHOD


def test_masked_numbers_give_a_full_match(engine: Engine) -> None:
    with Session(engine) as s:
        exam_doc = make_doc(s, "suggested_answer", 1, "2025-05")
        mtp = make_doc(s, "mtp", 1, "2026-01")
        base = " ".join(words(5))
        exam = make_item(s, exam_doc, base + " pay 100 now and 2,000 later")
        practice = make_item(s, mtp, base + " pay 7 now and 9,999 later")
        rebuild_links(s, frozenset({1}))
        assert links(s)[practice, exam] == ("asked_in_exam", 1.0)


def test_later_exam_repeats_earlier_one(engine: Engine) -> None:
    with Session(engine) as s:
        early = make_doc(s, "suggested_answer", 2, "2024-11")
        late = make_doc(s, "suggested_answer", 2, "2025-05")
        same = make_doc(s, "suggested_answer", 2, "2025-05")
        text = " ".join(words(7))
        first = make_item(s, early, text)
        repeat = make_item(s, late, text)
        make_item(s, same, text)  # same attempt: not a source for `repeat`
        summary = rebuild_links(s, frozenset({2}))
        found = links(s)
        assert found[repeat, first] == ("repeat_of", 1.0)
        assert all(key[1] == first for key in found)  # nothing points at a later exam
        assert summary[2].repeat_of == 2  # both 2025-05 papers repeat the 2024-11 one


def test_scope_and_filters(engine: Engine) -> None:
    with Session(engine) as s:
        exam_doc = make_doc(s, "suggested_answer", 1, "2025-05")
        other_paper = make_doc(s, "rtp", 2, "2025-05")
        rtp = make_doc(s, "rtp", 1, "2025-05")
        text = " ".join(words(9))
        exam = make_item(s, exam_doc, text)
        make_item(s, other_paper, text)  # a different paper never links
        short = make_item(s, rtp, "too short to compare")
        attention = make_item(s, rtp, text, status="attention")
        parent = make_item(s, rtp, text)
        child = make_item(s, rtp, "child text " + text, parent=parent)  # parent is not a leaf
        rebuild_links(s, frozenset({1}))
        found = links(s)
        assert {k[0] for k in found} == {child}
        assert {k[1] for k in found} == {exam}
        assert short not in {k[0] for k in found} and attention not in {k[0] for k in found}


def test_best_weak_match_and_never_both(engine: Engine) -> None:
    with Session(engine) as s:
        d1 = make_doc(s, "suggested_answer", 1, "2024-11")
        d2 = make_doc(s, "suggested_answer", 1, "2025-05")
        rtp = make_doc(s, "rtp", 1, "2026-01")
        e1 = make_item(s, d1, " ".join(words(1)))
        e2 = make_item(s, d2, blend(1, 2, 50))  # also close to e1
        only_weak = make_item(s, rtp, blend(1, 3, 20))
        mixed = make_item(s, rtp, blend(1, 4, 40))
        rebuild_links(s, frozenset({1}))
        found = links(s)
        weak = {k: v for k, v in found.items() if k[0] == only_weak}
        assert len(weak) <= 1  # one badge, the best match
        assert all(v[0] == "similar" for v in weak.values())
        assert {v[0] for k, v in found.items() if k[0] == mixed} == {"asked_in_exam"}
        assert {k[1] for k in found if k[0] == mixed} <= {e1, e2}


def test_rebuild_is_idempotent_and_replaces_stale_rows(engine: Engine) -> None:
    with Session(engine) as s:
        d1 = make_doc(s, "suggested_answer", 1, "2025-05")
        d2 = make_doc(s, "suggested_answer", 2, "2025-05")
        rtp1 = make_doc(s, "rtp", 1, "2025-05")
        rtp2 = make_doc(s, "rtp", 2, "2025-05")
        e1 = make_item(s, d1, " ".join(words(1)))
        e2 = make_item(s, d2, " ".join(words(2)))
        p1 = make_item(s, rtp1, " ".join(words(1)))
        p2 = make_item(s, rtp2, " ".join(words(2)))
        rebuild_links(s, frozenset({1, 2}))
        before = links(s)
        assert set(before) == {(p1, e1), (p2, e2)}
        assert rebuild_links(s, frozenset({1, 2}))[1].asked_in_exam == 1
        assert links(s) == before
        # change paper 1 only: its stale row goes, paper 2 stays
        s.get_one(Item, p1).question_text = " ".join(words(30))
        rebuild_links(s, frozenset({1}))
        assert set(links(s)) == {(p2, e2)}
