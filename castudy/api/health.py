"""`/ready` (D1 L0): unauthenticated readiness for the health check and the host scripts."""

from functools import cache

from alembic.script import ScriptDirectory
from fastapi import APIRouter, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from castudy.api.problems import PROBLEM_RESPONSES, ApiError
from castudy.api.schemas import Ready
from castudy.db.migrate import alembic_config
from castudy.db.models import SCHEMA

router = APIRouter(tags=["health"])


@cache
def code_migration_head() -> str:
    """The Alembic head this code expects (from the migration scripts, not the database)."""
    head = ScriptDirectory.from_config(alembic_config("postgresql://")).get_current_head()
    assert head is not None
    return head


@router.get("/ready", response_model=Ready, responses={503: PROBLEM_RESPONSES["4XX"]})
def ready(request: Request) -> Ready:
    """200 once the database answers and its migration matches this code; 503 otherwise."""
    from castudy.api.app import API_VERSION

    expected = code_migration_head()
    try:
        with request.app.state.engine.connect() as connection:
            current = connection.execute(
                text(f"select version_num from {SCHEMA}.alembic_version")
            ).scalar_one_or_none()
    except SQLAlchemyError as error:
        raise ApiError(503, "database_unavailable", type(error).__name__) from error
    if current != expected:
        raise ApiError(503, "migration_mismatch", f"database at {current}, code expects {expected}")
    return Ready(status="ready", api_version=API_VERSION, migration=expected)
