"""`/api/ready` (D1 L0)."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from castudy.api.app import API_VERSION
from castudy.api.health import code_migration_head
from castudy.db.models import SCHEMA


def test_ready_without_signing_in(anon: TestClient) -> None:
    response = anon.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "api_version": API_VERSION,
        "migration": code_migration_head(),
    }


def test_not_ready_when_the_database_is_behind(anon: TestClient, engine: Engine) -> None:
    head = code_migration_head()
    with engine.begin() as connection:
        connection.execute(text(f"update {SCHEMA}.alembic_version set version_num = 'old'"))
    try:
        response = anon.get("/api/ready")
        assert response.status_code == 503
        assert response.json()["code"] == "migration_mismatch"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text(f"update {SCHEMA}.alembic_version set version_num = :head"), {"head": head}
            )
