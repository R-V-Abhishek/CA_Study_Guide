"""Group documents into extraction units from manifest metadata (pure; contract 3).

Every document lands in exactly one unit's `documents`, so every document gets an
outcome. Pairing rules:
- MTP question ↔ answer by attempt, series (`part`) and paper; corrigenda by the same key.
- SA (per paper) ↔ QP by attempt and paper. QPs without an SA are deferred (D4).
- RTP per paper, with corrigenda/addenda of the same attempt and paper.
- Case-scenario booklet, with corrigenda of the same paper and edition.
- Group-wise RTP/SA files (paper NULL) go to `group_compilation`, which compares them with
  the per-paper files of the same attempt (S4).
"""

from collections import defaultdict
from collections.abc import Iterable

from castudy.extract.models import DocRef, ExtractionUnit, Family

GROUP_PAPERS = {1: (1, 2, 3), 2: (4, 5, 6)}

PAGE_TEXT_CATEGORIES = {
    "statutory_update": "statutory/judicial update: page text only",
    "judicial_update": "statutory/judicial update: page text only",
    "applicability_notice": "applicability notice: page text only",
    "section_weightage": "section weightage: page text only",
    "syllabus": "syllabus: page text only",
    "sm_corrigendum": "study-material corrigendum: page text only (B3 links it)",
}


def _key(doc: DocRef) -> str:
    return f"{doc.category}/{doc.document_id}"


def build_units(docs: Iterable[DocRef]) -> list[ExtractionUnit]:
    docs = sorted(docs, key=lambda d: d.document_id)
    units: list[ExtractionUnit] = []
    used: set[int] = set()

    def add(family: Family, primary: DocRef, reason: str | None = None, **parts: object) -> None:
        unit = ExtractionUnit(
            key=_key(primary),
            family=family,
            primary=primary,
            reason=reason,
            **parts,  # type: ignore[arg-type]
        )
        clash = {d.document_id for d in unit.documents} & used
        if clash:
            raise ValueError(f"documents {sorted(clash)} already belong to another unit")
        used.update(d.document_id for d in unit.documents)
        units.append(unit)

    by_cat: dict[str, list[DocRef]] = defaultdict(list)
    for doc in docs:
        by_cat[doc.category].append(doc)

    # MTP: question ↔ answer (+ corrigenda) by attempt, series and paper.
    mtp: dict[tuple[str | None, str | None, int | None], dict[str, list[DocRef]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for doc in by_cat["mtp"]:
        mtp[(doc.attempt, doc.part, doc.paper)][doc.role or ""].append(doc)
    for (attempt, series, paper), roles in sorted(mtp.items(), key=lambda kv: str(kv[0])):
        questions, answers = roles.get("question", []), roles.get("answer", [])
        corrigenda = tuple(roles.get("corrigendum", []))
        if len(questions) == 1 and len(answers) == 1:
            add("mtp", questions[0], answer=answers[0], corrigenda=corrigenda)
            continue
        for doc in [*questions, *answers, *corrigenda]:
            add(
                "unpaired",
                doc,
                f"MTP {attempt} {series} P{paper}: "
                f"{len(questions)} question / {len(answers)} answer files",
            )

    # SA ↔ QP.
    qps = {(d.attempt, d.paper): d for d in by_cat["question_paper"]}
    for doc in by_cat["suggested_answer"]:
        if doc.paper is None:
            continue  # group-wise; below
        if doc.role == "answer":
            qp = qps.pop((doc.attempt, doc.paper), None)
            add("qp_sa", doc, qp=qp)
        else:
            add("page_text", doc, "examiner's comments: page text only")
    for qp in qps.values():
        add("deferred", qp, "excluded: awaiting SA (D4); OCR page text only")

    # RTP per paper with corrigenda/addenda.
    rtp_corr: dict[tuple[str | None, int | None], list[DocRef]] = defaultdict(list)
    for doc in by_cat["rtp"]:
        if doc.role == "corrigendum":
            rtp_corr[(doc.attempt, doc.paper)].append(doc)
    for doc in by_cat["rtp"]:
        if doc.role != "corrigendum" and doc.paper is not None:
            add("rtp", doc, corrigenda=tuple(rtp_corr.pop((doc.attempt, doc.paper), [])))
    for orphans in rtp_corr.values():
        for doc in orphans:
            add("page_text", doc, "RTP corrigendum without its RTP: page text only")

    # Group-wise RTP/SA compilations (S4), compared with the per-paper files.
    for category in ("rtp", "suggested_answer"):
        for doc in by_cat[category]:
            if doc.paper is not None or doc.role == "corrigendum":
                continue
            related = tuple(
                d
                for d in by_cat[category]
                if d.attempt == doc.attempt
                and d.paper in GROUP_PAPERS.get(doc.group_no or 0, ())
                and d.role in ("answer", "combined")
            )
            add("group_compilation", doc, related=related)

    # Booklets with corrigenda of the same paper and edition.
    booklet_corr: dict[tuple[int | None, str | None], list[DocRef]] = defaultdict(list)
    for doc in by_cat["case_scenario"]:
        if doc.role == "corrigendum":
            booklet_corr[(doc.paper, doc.edition or doc.attempt)].append(doc)
    for doc in by_cat["case_scenario"]:
        if doc.role != "corrigendum":
            key = (doc.paper, doc.edition or doc.attempt)
            add("booklet", doc, corrigenda=tuple(booklet_corr.pop(key, [])))
    for orphans in booklet_corr.values():
        for doc in orphans:
            add("page_text", doc, "booklet corrigendum without its booklet: page text only")

    for doc in by_cat["ibs_case_digest"]:
        add("ibs", doc)
    for doc in by_cat["model_test_paper"]:
        add("model_test_paper", doc)
    for doc in by_cat["study_material"]:
        add("study_material", doc)
    for category, reason in PAGE_TEXT_CATEGORIES.items():
        for doc in by_cat[category]:
            add("page_text", doc, reason)

    missing = [d.document_id for d in docs if d.document_id not in used]
    if missing:
        raise ValueError(f"documents with no unit: {missing}")
    return sorted(units, key=lambda u: u.primary.document_id)
