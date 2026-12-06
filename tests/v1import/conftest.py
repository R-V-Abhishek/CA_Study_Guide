from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.testing.api import Seed, seed_library
from castudy.testing.v1 import synthetic_export, with_counts
from castudy.v1import.models import V1Export


@pytest.fixture
def seed(engine: Engine) -> Seed:
    with Session(engine) as session:
        result = seed_library(session)
        session.commit()
    return result


@pytest.fixture
def make_export() -> Callable[..., V1Export]:
    def make(edit: Callable[[dict[str, Any]], None] | None = None) -> V1Export:
        raw = synthetic_export()
        if edit:
            edit(raw)
        return V1Export.model_validate(with_counts(raw))

    return make


@pytest.fixture
def report(tmp_path: Path) -> Path:
    return tmp_path / "report.json"
