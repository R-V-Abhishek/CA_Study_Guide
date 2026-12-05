"""A small hand-made concept fixture (B3 L0) for lanes B and C: synthetic text, no ICAI text.

Paper 1 has one module with two chapters (C1 with units, C2 without), paper 4 has two
chapters with Income-tax Act, 2025 sections, and paper 6 the thin syllabus tree.
"""

import hashlib

from castudy.concepts.models import ConceptNode, ConceptTree, SourceFile


def sha(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def _node(path: str, title: str, ordinal: int, **extra: object) -> ConceptNode:
    from castudy.concepts.models import path_kind

    return ConceptNode(
        paper=int(path[1]),
        kind=path_kind(path),
        path=path,
        title=title,
        ordinal=ordinal,
        source="contents" if "/" in path else "part",
        **extra,  # type: ignore[arg-type]
    )


P1_U1 = sha("p1-c1-u1")
P1_U2 = sha("p1-c1-u2")
P1_C2 = sha("p1-c2")
P1_PRACTICE = sha("p1-practice")
P4_C1 = sha("p4-c1")
P4_C2 = sha("p4-c2")


def fixture_trees() -> dict[int, ConceptTree]:
    p1 = _node(
        "P1",
        "Financial Reporting",
        1,
        children=(
            _node(
                "P1/M1",
                "Module 1",
                1,
                children=(
                    _node(
                        "P1/M1/C1",
                        "Ind AS on Assets",
                        1,
                        children=(
                            _node(
                                "P1/M1/C1/U1",
                                'Ind AS 2 "Inventories"',
                                1,
                                document_sha256=P1_U1,
                                page_start=1,
                                page_end=4,
                                children=(
                                    _node(
                                        "P1/M1/C1/U1/T1",
                                        "Measurement of inventories",
                                        1,
                                        document_sha256=P1_U1,
                                        page_start=2,
                                        page_end=3,
                                    ),
                                    _node(
                                        "P1/M1/C1/U1/T2",
                                        "Cost formulas",
                                        2,
                                        document_sha256=P1_U1,
                                        page_start=4,
                                        page_end=4,
                                    ),
                                ),  # fmt: skip
                            ),
                            _node(
                                "P1/M1/C1/U2",
                                'Ind AS 16 "Property, Plant and Equipment"',
                                2,
                                document_sha256=P1_U2,
                                page_start=1,
                                page_end=3,
                            ),
                        ),
                    ),
                    _node(
                        "P1/M1/C2",
                        'Ind AS 116 "Leases"',
                        2,
                        document_sha256=P1_C2,
                        page_start=1,
                        page_end=4,
                        children=(
                            _node(
                                "P1/M1/C2/T1",
                                "Lessee accounting",
                                1,
                                document_sha256=P1_C2,
                                page_start=2,
                                page_end=3,
                            ),
                            _node(
                                "P1/M1/C2/T2",
                                "Sale and leaseback [Ind AS 116]",
                                2,
                                document_sha256=P1_C2,
                                page_start=4,
                                page_end=4,
                            ),
                        ),  # fmt: skip
                    ),
                ),
            ),
        ),
    )
    p4 = _node(
        "P4",
        "Direct Tax Laws & International Taxation",
        1,
        children=(
            _node(
                "P4/M1",
                "Module 1",
                1,
                children=(
                    _node(
                        "P4/M1/C1",
                        "Capital Gains",
                        1,
                        document_sha256=P4_C1,
                        page_start=1,
                        page_end=3,
                        children=(
                            _node(
                                "P4/M1/C1/T1",
                                "Charge of capital gains [Section 67]",
                                1,
                                document_sha256=P4_C1,
                                page_start=2,
                                page_end=3,
                            ),
                        ),  # fmt: skip
                    ),
                    _node(
                        "P4/M1/C2",
                        "Deduction of Tax at Source",
                        2,
                        document_sha256=P4_C2,
                        page_start=1,
                        page_end=3,
                        children=(
                            _node(
                                "P4/M1/C2/T1",
                                "Rates of TDS [Section 393]",
                                1,
                                document_sha256=P4_C2,
                                page_start=2,
                                page_end=3,
                            ),
                        ),  # fmt: skip
                    ),
                ),
            ),
        ),
    )
    p6 = _node(
        "P6",
        "Integrated Business Solutions",
        1,
        children=(
            ConceptNode(
                paper=6,
                kind="chapter",
                path="P6/C1",
                ordinal=1,
                source="syllabus",
                title="Corporate and Economic Laws",
            ),
            ConceptNode(
                paper=6,
                kind="chapter",
                path="P6/C2",
                ordinal=2,
                source="syllabus",
                title="Strategic Cost & Performance Management",
            ),
            ConceptNode(
                paper=6,
                kind="chapter",
                path="P6/C3",
                ordinal=3,
                source="syllabus",
                title="Strategic Management",
            ),
        ),  # fmt: skip
    )
    return {
        1: ConceptTree(edition="2027-05", paper=1, root=p1),
        4: ConceptTree(edition="2027-05", paper=4, root=p4),
        6: ConceptTree(edition="2027-05", paper=6, root=p6),
    }


def _file(sha256: str, paper: int, part: str, title: str, pages: tuple[str, ...]) -> SourceFile:
    return SourceFile(
        document_id=int(sha256[:6], 16),
        sha256=sha256,
        category="study_material",
        paper=paper,
        part=part,
        title=title,
        edition="2027-05",
        attempt=None,
        role="reference",
        extract_status="ok",
        pages=pages,
    )


def fixture_files() -> dict[int, list[SourceFile]]:
    return {
        1: [
            _file(
                P1_U1,
                1,
                "M1/Ch1/U1",
                'Unit 1: Ind AS 2 "Inventories"',
                (
                    "UNIT 1 IND AS 2 INVENTORIES learning outcomes",
                    "Inventories are measured at the lower of cost and net realisable value. Net "
                    "realisable value is the estimated selling price less costs to complete.",
                    "Costs of purchase, conversion costs and abnormal wastage of materials; write "
                    "down of inventories to net realisable value under Ind AS 2.",
                    "Cost formulas: FIFO and weighted average cost formula for inventories that "
                    "are ordinarily interchangeable; specific identification of costs.",
                ),
            ),
            _file(
                P1_U2,
                1,
                "M1/Ch1/U2",
                'Unit 2: Ind AS 16 "Property, Plant and Equipment"',
                (
                    "UNIT 2 IND AS 16 PROPERTY PLANT AND EQUIPMENT",
                    "Depreciation of property, plant and equipment over the useful life; residual "
                    "value and depreciation method reviewed annually under Ind AS 16.",
                    "Revaluation model: revaluation surplus credited to other comprehensive "
                    "income; "
                    "derecognition of an item of property, plant and equipment.",
                ),
            ),
            _file(
                P1_C2,
                1,
                "M1/Ch2",
                'Chapter 2: Ind AS 116 "Leases"',
                (
                    "CHAPTER 2 IND AS 116 LEASES",
                    "A lessee recognises a right-of-use asset and a lease liability at the "
                    "commencement date; the lease liability is the present value of lease "
                    "payments.",
                    "Lessee accounting: interest on the lease liability and depreciation of the "
                    "right-of-use asset; short-term leases and leases of low value assets.",
                    "Sale and leaseback transactions under Ind AS 116: whether the transfer of the "
                    "asset is a sale under Ind AS 115.",
                ),
            ),
            _file(
                P1_PRACTICE,
                1,
                "practice-questions-M1",
                "Practice Questions",
                (
                    "PRACTICE QUESTIONS",
                    "INDIAN ACCOUNTING STANDARD 2: INVENTORIES Question 1 ...",
                ),
            ),
        ],
        4: [
            _file(
                P4_C1,
                4,
                "M1/Ch1",
                "Chapter 1: Capital Gains",
                (
                    "CHAPTER 1 CAPITAL GAINS",
                    "Capital gains arising from the transfer of a capital asset are chargeable "
                    "under "
                    "section 67 of the Income-tax Act, 2025; cost of acquisition and indexation.",
                    "Long-term capital asset, holding period, exemption on reinvestment in a "
                    "residential house; computation of capital gains on transfer of land.",
                ),
            ),
            _file(
                P4_C2,
                4,
                "M1/Ch2",
                "Chapter 2: Deduction of Tax at Source",
                (
                    "CHAPTER 2 DEDUCTION OF TAX AT SOURCE",
                    "Tax deducted at source on payments to residents under section 393: salary, "
                    "interest, rent, fees for professional services and contract payments.",
                    "Rates of TDS, threshold limits, deductor obligations and the TDS certificate; "
                    "consequences of failure to deduct tax at source.",
                ),
            ),
        ],
    }
