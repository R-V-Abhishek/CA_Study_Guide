from castudy.extract.pages import (
    Line,
    PageText,
    build_vocabulary,
    mark_furniture,
    merge_rows,
    normalise_text,
    span_text,
    vocabulary_score,
)


def test_rupee_glyph_from_rupee_font_and_standalone_backtick() -> None:
    assert span_text({"text": "` 5,000", "font": "Rupee"}) == "₹ 5,000"
    assert span_text({"text": "`", "font": "CIDFont+F3"}) == "₹"
    assert span_text({"text": "use `code`", "font": "Arial"}) == "use `code`"


def test_normalise_ligatures_and_spaces() -> None:
    assert normalise_text("ﬁnal    ﬂow\t x") == "final flow x"


def _line(x0: float, y0: float, text: str) -> Line:
    return Line(page_no=1, bbox=(x0, y0, x0 + 8 * len(text), y0 + 10), text=text)


def test_merge_rows_keeps_table_cells_apart_on_one_line() -> None:
    rows = merge_rows([_line(50, 100, "1."), _line(120, 101, "(B)"), _line(50, 120, "2.")])
    assert [r.text for r in rows] == ["1.   (B)", "2."]


def _page(no: int, *texts: tuple[float, str]) -> PageText:
    return PageText(
        page_no=no,
        source="native",
        lines=tuple(_line(50, y, t) for y, t in texts),
        height=800,
    )


def test_furniture_marks_running_headers_and_page_numbers_only() -> None:
    pages = [
        _page(n, (20, f"REVISION TEST PAPER {n}"), (400, "Question 1 body"), (780, str(n)))
        for n in range(1, 5)
    ]
    marked = mark_furniture(pages)
    for page in marked:
        assert [line.furniture for line in page.lines] == [True, False, True]


def test_furniture_never_hides_question_headings() -> None:
    pages = [_page(n, (20, "Question 1"), (400, "body")) for n in range(1, 5)]
    assert not any(line.furniture for page in mark_furniture(pages) for line in page.lines)


def test_vocabulary_score() -> None:
    from collections import Counter

    vocabulary = build_vocabulary(Counter({"income": 3, "tax": 2, "assessee": 2, "rare": 1}))
    assert vocabulary == frozenset({"income", "tax", "assessee"})
    good = "income tax assessee " * 4
    assert vocabulary_score(good, vocabulary) == 1.0
    assert vocabulary_score("short text", vocabulary) is None
    noisy = "income tax ofMr sss qqq " * 3
    assert vocabulary_score(noisy, vocabulary) == 0.4


def test_text_helpers() -> None:
    from decimal import Decimal

    from castudy.extract.text import blocks_of, option_letter, span_of, split_marks

    assert split_marks("What is the total income?   (2 Marks)") == (
        "What is the total income?",
        Decimal(2),
    )
    assert split_marks("No marks here") == ("No marks here", None)
    assert option_letter("(c) ₹ 5,000") == "C" and option_letter("(i) not an option") is None
    lines = [
        Line(page_no=2, bbox=(50, 100, 300, 110), text="a"),
        Line(page_no=3, bbox=(40, 60, 500, 70), text="b"),
    ]
    assert (span_of(lines).start, span_of(lines).end) == (2, 3)
    assert [b.page_no for b in blocks_of(lines)] == [2, 3]


def test_page_numbers_inside_the_body_area_follow_the_page_numbering() -> None:
    from dataclasses import replace

    from castudy.extract.pages import mark_furniture
    from castudy.testing.pages import page

    body = "A made-up paragraph about depreciation.\nIt continues here."
    texts = [f"{body}\n{n + 2}" for n in range(1, 5)] + [f"{body}\nTotal\n9"]

    # A tall page: the numbers sit far above the bottom 10% zone, as on MTP pages.
    def mid_page(n: int, text: str) -> PageText:
        raw = page(n, text)
        lines = tuple(
            replace(line, bbox=(line.bbox[0], line.bbox[1] + 400, line.bbox[2], line.bbox[3] + 400))
            for line in raw.lines
        )
        return replace(raw, lines=lines, height=792.0)

    read = mark_furniture([mid_page(n, text) for n, text in enumerate(texts, start=1)])
    last = [p.lines[-1] for p in read]
    assert [line.furniture for line in last[:4]] == [True] * 4
    assert not last[4].furniture  # "9" on page 5 is not page 5 + 2
    assert read[0].body[-1].text == "It continues here."


def test_wrapped_running_header_line_is_furniture() -> None:
    from dataclasses import replace

    from castudy.extract.pages import mark_furniture
    from castudy.testing.pages import page

    def at(n: int, rows: list[tuple[float, str]]) -> PageText:
        raw = page(n, "\n".join(text for _, text in rows))
        lines = tuple(
            replace(line, bbox=(50.0, y, 545.0, y + 12))
            for line, (y, _) in zip(raw.lines, rows, strict=True)
        )
        return replace(raw, lines=lines, height=842.0)

    words = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
    odd = [(112.0, "MADE-UP HEADER FOR A"), (122.0, "LONG PAPER TITLE")]
    even = [(106.0, "EXAMINATION: JANUARY 2026")]
    read = mark_furniture(
        [
            at(n, (odd if n % 2 else even) + [(155.0, f"{words[n - 1]} body text.")])
            for n in range(1, 7)
        ]
    )
    assert [line.text for line in read[0].body] == ["Alpha body text."]
    assert [line.text for line in read[1].body] == ["Bravo body text."]


def test_drop_option_heading() -> None:
    from castudy.extract.text import drop_option_heading

    assert drop_option_heading("Which is correct?\nOptions:") == "Which is correct?"
    assert drop_option_heading("Which is correct?\n  Options") == "Which is correct?"
    assert drop_option_heading("Which options are correct?") == "Which options are correct?"
