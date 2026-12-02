from castudy.acquire.scope import Facts, decide, missing_metadata, target_editions

CDN = "https://resource.cdn.icai.org"


def sm(n: int, paper: int, edition: str, language: str = "en") -> Facts:
    return Facts(
        url=f"{CDN}/{n}sm.pdf", category="study_material", paper=paper, edition=edition,
        language=language, part="M1/Ch1",
    )  # fmt: skip


def test_edition_choice_and_pending() -> None:
    facts = [
        sm(1, 1, "2026-05"),
        sm(2, 1, "2027-05"),  # P1: target edition is out
        sm(3, 1, "2027-11"),  # later than target
        sm(4, 2, "2025-05"),
        sm(5, 2, "2026-05"),  # P2 lags: latest edition ≤ target is May 2026
        sm(6, 2, "2027-05", language="hi"),  # Hindi does not choose the edition
        sm(7, 3, "2023-05"),  # old scheme
    ]
    result = decide(facts)
    assert result.target_editions == {1: "2027-05", 2: "2026-05", 3: "2023-05"}
    assert result.edition_pending == {2, 3}
    reasons = {fact.url.removeprefix(f"{CDN}/"): result.decisions[fact.url] for fact in facts}
    assert reasons["1sm.pdf"].reason == "older edition"
    assert reasons["2sm.pdf"].download and reasons["2sm.pdf"].reason is None
    assert reasons["3sm.pdf"].reason == "later edition"
    assert reasons["4sm.pdf"].reason == "older edition"
    assert reasons["5sm.pdf"].download
    assert reasons["6sm.pdf"].reason == "hindi"
    assert reasons["7sm.pdf"].reason == "old scheme"


def test_only_later_editions_choose_the_earliest() -> None:
    assert target_editions([sm(1, 4, "2028-05"), sm(2, 4, "2027-11")]) == {4: "2027-11"}


def test_attempt_rules_and_default_download() -> None:
    facts = [
        Facts(url=f"{CDN}/a.pdf", category="rtp", paper=1, attempt="2023-11", role="question"),
        Facts(url=f"{CDN}/b.pdf", category="rtp", paper=1, attempt="2024-05", role="question"),
        Facts(url=f"{CDN}/c.pdf", category="rtp", paper=1, attempt="2026-11", language="hi"),
        Facts(url=f"{CDN}/d.pdf", category="syllabus"),
        Facts(url=f"{CDN}/e.pdf", category="study_material"),  # no metadata: downloaded
        Facts(url=f"{CDN}/f.pdf", category="sm_corrigendum", paper=2, edition="2023-11"),
    ]
    decisions = decide(facts).decisions
    assert [decisions[fact.url].reason for fact in facts] == [
        "old scheme", None, "hindi", None, None, "old scheme",
    ]  # fmt: skip


def test_missing_metadata_per_category() -> None:
    assert missing_metadata(Facts(url="u", category="study_material")) == [
        "paper", "edition", "part",
    ]  # fmt: skip
    assert missing_metadata(Facts(url="u", category="rtp", group_no=1)) == ["attempt", "role"]
    assert (
        missing_metadata(
            Facts(url="u", category="suggested_answer", paper=4, attempt="2026-11", role="answer")
        )
        == []
    )
    assert missing_metadata(Facts(url="u", category="judicial_update", paper=4)) == [
        "attempt or edition"
    ]
    assert missing_metadata(Facts(url="u", category="mtp", paper=1, attempt="2027-05")) == [
        "series (part S1/S2)", "role",
    ]  # fmt: skip
    assert missing_metadata(Facts(url="u", category="model_test_paper")) == ["paper or group"]
    assert missing_metadata(Facts(url="u", category="syllabus")) == []


def test_corrigenda_follow_the_chosen_edition() -> None:
    old = Facts(url=f"{CDN}/8c.pdf", category="sm_corrigendum", paper=4, edition="2026-05")
    new = Facts(url=f"{CDN}/9c.pdf", category="sm_corrigendum", paper=4, edition="2027-05")
    result = decide([sm(1, 4, "2026-05"), sm(2, 4, "2027-05"), old, new])
    assert result.decisions[old.url].reason == "older edition"
    assert result.decisions[new.url].download
