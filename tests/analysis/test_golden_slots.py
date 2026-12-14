"""Exit criterion 2: the P2 and P3 slot maps of every held attempt, checked by the integrator
against the question papers (2026-12-13) and pinned here as structure only (no ICAI text).

Known upstream gaps, shown honestly as cells without a total (B2 extraction, not A1):
P2 2024-11 Q4 and P2 2026-01 Q5 are under review with no parts; P3 2025-09 Q2(b), Q2(c) and
Q4(a) lack printed marks. Skipped without the dev database; set CASTUDY_UPDATE_GOLDEN=1 to
rewrite after a reviewed change.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from castudy.analysis.views import slot_map
from castudy.db.models import ExamSlot
from castudy.settings import get_settings

GOLDEN = Path(__file__).parent / "golden_slots.json"
PAPERS = (2, 3)


def _dev_engine() -> Engine | None:
    try:
        engine = create_engine(get_settings().database_url, connect_args={"connect_timeout": 2})
        with Session(engine) as session:
            held = session.scalar(
                select(func.count()).select_from(ExamSlot).where(ExamSlot.paper.in_(PAPERS))
            )
    except Exception:
        return None
    return engine if held else None


def snapshot(session: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for paper in PAPERS:
        body = slot_map(session, paper)
        for row in body.rows:
            for cell in row.cells:
                key = f"P{paper} {cell.attempt}"
                out.setdefault(key, []).append(
                    [
                        row.number,
                        cell.kind,
                        None if cell.marks is None else str(cell.marks),
                        cell.parts,
                        cell.choice_group,
                        cell.has_or,
                    ]
                )
    return dict(sorted(out.items()))


def test_p2_p3_slot_maps_match_the_golden_structure() -> None:
    engine = _dev_engine()
    if engine is None:
        pytest.skip("no dev database with analysed P2/P3 exam papers")
    with Session(engine) as session:
        got = snapshot(session)
    engine.dispose()
    if os.environ.get("CASTUDY_UPDATE_GOLDEN"):
        GOLDEN.write_text(json.dumps(got, indent=1) + "\n")
    assert got == json.loads(GOLDEN.read_text())
