"""Scope rules: which discovered files are downloaded, and which are recorded as skipped.

Pure and deterministic: the decision for a URL depends only on the full set of facts passed
in (this run's links merged over the manifest), never on order, clock or network.

Rules, first match wins:
1. `language == "hi"` → skip, "hindi".
2. `attempt` (or `edition` when there is no attempt) earlier than `CURRENT_SCHEME_FROM`
   → skip, "old scheme".
3. Study material with paper and edition: per paper, the target edition is the latest
   English edition that applies to `TARGET_ATTEMPT` (max edition ≤ target). Other editions
   are skipped as "older edition" or "later edition". When the paper only has editions
   later than the target, the earliest of them is chosen. A chosen edition earlier than
   `TARGET_ATTEMPT` makes the paper `edition_pending` (its May 2027 edition is not out).
   Study material without paper or edition is downloaded and reported as missing metadata.
4. Everything else in the vocabulary is downloaded.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from castudy.acquire.models import CURRENT_SCHEME_FROM, TARGET_ATTEMPT, DiscoveredLink
from castudy.db.models import SourceItem


@dataclass(frozen=True)
class Facts:
    """The metadata scope and completeness rules read (a link or a manifest row)."""

    url: str
    category: str
    paper: int | None = None
    group_no: int | None = None
    attempt: str | None = None
    edition: str | None = None
    language: str = "en"
    role: str | None = None
    part: str | None = None

    @classmethod
    def of_link(cls, link: DiscoveredLink) -> "Facts":
        return cls(
            url=link.url, category=link.category, paper=link.paper, group_no=link.group_no,
            attempt=link.attempt, edition=link.edition, language=link.language,
            role=link.role, part=link.part,
        )  # fmt: skip

    @classmethod
    def of_row(cls, row: SourceItem) -> "Facts":
        return cls(
            url=row.url, category=row.category, paper=row.paper, group_no=row.group_no,
            attempt=row.attempt, edition=row.edition, language=row.language,
            role=row.role, part=row.part,
        )  # fmt: skip


@dataclass(frozen=True)
class Decision:
    download: bool
    reason: str | None = None  # set exactly when skipped


DOWNLOAD = Decision(True)


@dataclass
class ScopeResult:
    decisions: dict[str, Decision] = field(default_factory=dict)
    # paper → the study-material edition chosen for TARGET_ATTEMPT
    target_editions: dict[int, str] = field(default_factory=dict)
    # papers whose chosen edition is earlier than TARGET_ATTEMPT
    edition_pending: set[int] = field(default_factory=set)


def target_editions(facts: Iterable[Facts]) -> dict[int, str]:
    """Per paper, the study-material edition chosen for `TARGET_ATTEMPT` (rule 3)."""
    editions: dict[int, set[str]] = {}
    for fact in facts:
        if (
            fact.category == "study_material"
            and fact.language == "en"
            and fact.paper is not None
            and fact.edition is not None
        ):
            editions.setdefault(fact.paper, set()).add(fact.edition)
    chosen: dict[int, str] = {}
    for paper, values in sorted(editions.items()):
        applicable = [value for value in values if value <= TARGET_ATTEMPT]
        chosen[paper] = max(applicable) if applicable else min(values)
    return chosen


def decide(facts: Iterable[Facts]) -> ScopeResult:
    """A decision for every URL in `facts` (rules in the module docstring)."""
    items = list(facts)
    result = ScopeResult(target_editions=target_editions(items))
    result.edition_pending = {
        paper for paper, edition in result.target_editions.items() if edition < TARGET_ATTEMPT
    }
    for fact in items:
        result.decisions[fact.url] = _decide_one(fact, result.target_editions)
    return result


def _decide_one(fact: Facts, targets: dict[int, str]) -> Decision:
    if fact.language == "hi":
        return Decision(False, "hindi")
    period = fact.attempt or fact.edition
    if period is not None and period < CURRENT_SCHEME_FROM:
        return Decision(False, "old scheme")
    # A study-material corrigendum matters only for the edition we download (B1 plan, scope).
    if (
        fact.category in ("study_material", "sm_corrigendum")
        and fact.paper is not None
        and (fact.edition is not None)
    ):
        target = targets.get(fact.paper)
        if target is not None and fact.edition < target:
            return Decision(False, "older edition")
        if target is not None and fact.edition > target:
            return Decision(False, "later edition")
    return DOWNLOAD


def missing_metadata(fact: Facts) -> list[str]:
    """Required fields this item lacks, per category. Reported, never guessed."""
    missing: list[str] = []

    def need(name: str, present: bool) -> None:
        if not present:
            missing.append(name)

    period = fact.attempt is not None or fact.edition is not None
    match fact.category:
        case "study_material":
            need("paper", fact.paper is not None)
            need("edition", fact.edition is not None)
            need("part", fact.part is not None)
        case "rtp" | "question_paper" | "suggested_answer":
            need("attempt", fact.attempt is not None)
            need("paper or group", fact.paper is not None or fact.group_no is not None)
            need("role", fact.role is not None)
        case "sm_corrigendum" | "statutory_update" | "judicial_update" | "case_scenario":
            need("paper", fact.paper is not None)
            need("attempt or edition", period)
        case "mtp":
            need("paper", fact.paper is not None)
            need("attempt", fact.attempt is not None)
            need("series (part S1/S2)", fact.part in ("S1", "S2"))
            need("role", fact.role is not None)
        case "model_test_paper":
            need("paper or group", fact.paper is not None or fact.group_no is not None)
        case _:
            pass
    return missing
