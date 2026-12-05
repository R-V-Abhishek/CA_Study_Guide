from castudy.concepts.links import corrigendum_targets, outdated_flags
from castudy.concepts.models import TagItem, UpdateBlock


def _item(
    item_id: int, paper: int, text: str, attempt: str | None, category: str = "rtp"
) -> TagItem:
    return TagItem(
        item_id=item_id, document_sha256="e" * 64, number=f"Q{item_id}", parent_item_id=None,
        paper=paper, category=category, kind="question", attempt=attempt, edition=None,
        part=None, meta={}, question_text=text, answer_text="",
    )  # fmt: skip


BLOCK = UpdateBlock(
    document_sha256="f" * 64,
    kind="statutory_update",
    paper=5,
    attempt="2026-11",
    path="P5/M1/C6",
    chapter_label="CHAPTER 6",
    title="Amendment in the list of notified supplies [Section 15(5)]",
    keys=("GST:15", "GST:2"),
    page_start=15,
    page_end=16,
)


def test_amended_needs_a_later_update_and_the_heading_key() -> None:
    items = [
        _item(1, 5, "value of supply under section 15 of the CGST Act", "2025-05"),
        _item(2, 5, "value of supply under section 15 of the CGST Act", "2026-11"),  # same time
        _item(3, 5, "definition in section 2 of the CGST Act", "2025-05"),  # body key only
        _item(4, 5, "value of supply under section 15", None, "study_material"),
    ]
    flags = outdated_flags(items, [BLOCK], {})
    assert set(flags) == {1}
    assert "amended: GST:15" in flags[1]


def test_amended_ignores_body_keys_and_wrong_part_keys() -> None:
    no_heading_key = BLOCK.model_copy(
        update={"title": "Amendments in the list of notified services", "keys": ("GST:22",)}
    )
    customs = BLOCK.model_copy(
        update={"path": "P5/M4/C3", "title": "Reference of rule 9A added in rule 10(1)"}
    )
    items = [
        _item(1, 5, "registration under section 22 of the CGST Act", "2025-05"),
        _item(2, 5, "return under rule 10 of the CGST Rules", "2025-05"),
    ]
    assert outdated_flags(items, [no_heading_key, customs], {}) == {}


def test_repealed_income_tax_act() -> None:
    items = [
        _item(1, 4, "deduction under section 80C", "2026-05"),
        _item(2, 4, "deduction under section 123", "2027-05"),
        _item(3, 6, "TDS under section 194J of the Income-tax Act, 1961", "2025-09"),
        _item(4, 6, "deduction under section 80C", "2025-09"),  # P6 bare section: no Act known
    ]
    flags = outdated_flags(items, [], {})
    assert set(flags) == {1, 3}
    assert "repealed_act: cites IT1961:80C" in flags[1]


def test_corrigendum_targets() -> None:
    numbers = {1: "Q2", 2: "Q2/(a)", 3: "MCQ 10", 4: "CS 27/MCQ 6", 5: "Q11 alt"}
    assert corrigendum_targets("In the answer of Question No. 2(a) of Part II", numbers) == [1]
    assert corrigendum_targets("read the date in MCQ No.10.", numbers) == [3]
    assert corrigendum_targets("In MCQ 6, option (c)", numbers) == [4]
    assert corrigendum_targets("answer to Question 11 of the RTP", numbers) == [5]
    assert corrigendum_targets("refer the modified descriptive Answer 2(a).", numbers) == [1]
    mtp = {1: "Q1", 2: "CS II/MCQ 8", 3: "CS II/MCQ 9", 4: "CS III/MCQ 12", 5: "MCQ 13"}
    text = "refer the modified Answers to Question No. 8,9 & 12 of Division-A: Case Scenario"
    assert corrigendum_targets(text, mtp) == [2, 3, 4]
