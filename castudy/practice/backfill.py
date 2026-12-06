"""Fill `document.max_marks` and `document.choices` for papers extracted before B4.

The extractors are deterministic, so this re-runs them for the question-paper units only
(MTPs and question paper + suggested answer pairs) and writes just those two columns:
no items, pages or signatures change.
"""

import os
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from sqlalchemy.orm import Session

from castudy.extract.persist import save_blueprint
from castudy.extract.process import ProcessConfig, process_unit
from castudy.extract.run import load_docrefs
from castudy.extract.units import build_units

PAPER_FAMILIES = ("mtp", "qp_sa")


def backfill_blueprints(
    session: Session,
    config: ProcessConfig,
    *,
    jobs: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> Counter[str]:
    units = [u for u in build_units(load_docrefs(session)) if u.family in PAPER_FAMILIES]
    units.sort(key=lambda u: -sum(d.page_count for d in u.documents))
    jobs = jobs or max(1, (os.cpu_count() or 2) - 1)
    outcome: Counter[str] = Counter()
    work = partial(process_unit, config=config)
    with ProcessPoolExecutor(jobs) as pool:
        for done, processed in enumerate(pool.map(work, units), start=1):
            if processed.outcome == "failed":
                outcome["failed"] += 1
            else:
                save_blueprint(session, processed)
                outcome["with_max_marks" if processed.result.max_marks else "no_max_marks"] += 1
            session.commit()
            if progress and (done % 25 == 0 or done == len(units)):
                progress(f"{done}/{len(units)} units")
    return outcome
