"""The frozen API contract (B4 L0): snapshot, auth on every route, problems, session."""

import json
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from castudy.api.app import create_app
from castudy.api.auth import CSRF_HEADER
from castudy.settings import Settings
from castudy.testing.api import Seed

SNAPSHOT = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"
PUBLIC = {
    ("POST", "/api/auth/dev-login"),
    ("GET", "/api/auth/login"),
    ("GET", "/api/auth/callback"),
}


def render_schema(app: FastAPI) -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def test_served_schema_matches_snapshot() -> None:
    served = render_schema(create_app(Settings(env="test")))
    assert SNAPSHOT.read_text() == served, "run `uv run caf2 api-schema --write` (integrator)"


def _routes(app: FastAPI) -> list[tuple[str, str]]:
    return sorted(
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )


def test_every_route_requires_a_session(anon: TestClient, app: FastAPI) -> None:
    for method, path in _routes(app):
        if (method, path) in PUBLIC:
            continue
        response = anon.request(method, re.sub(r"\{[^}]+\}", "1", path))
        assert response.status_code == 401, (method, path, response.text)
        body = response.json()
        assert body["code"] == "session_expired"
        assert response.headers["content-type"].startswith("application/problem+json")


def test_every_route_answers_with_documented_problems(app: FastAPI) -> None:
    schema = app.openapi()
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            assert "4XX" in operation["responses"], (method, path)
            if "422" in operation["responses"]:
                ref = operation["responses"]["422"]["content"]["application/json"]["schema"]
                assert ref["$ref"].endswith("/Problem"), (method, path)


def test_csrf_header_required_on_writes(client: TestClient) -> None:
    token = client.headers.pop(CSRF_HEADER)
    response = client.put("/api/settings", json={})
    assert response.status_code == 403
    assert response.json()["code"] == "csrf_rejected"
    client.headers[CSRF_HEADER] = token
    assert client.put("/api/settings", json={}).status_code == 200


def test_dev_login_refused_in_production(engine: Engine, api_settings: Settings) -> None:
    production = api_settings.model_copy(
        update={
            "env": "production",
            "public_base_url": "https://study.example.test",
            "oidc_issuer": "https://tenant.example.test/",
            "oidc_client_id": "client",
            "oidc_client_secret": SecretStr("secret"),
            "oidc_redirect_uri": "https://study.example.test/api/auth/callback",
            "auth_allowed_emails": "owner@example.test",
        }
    )
    with TestClient(create_app(production, engine)) as test_client:
        response = test_client.post("/api/auth/dev-login", json={})
    assert response.status_code == 403
    assert response.json()["code"] == "dev_login_refused"


def test_dev_login_refused_for_non_loopback_in_development(
    engine: Engine, api_settings: Settings
) -> None:
    dev = api_settings.model_copy(update={"env": "development"})
    with TestClient(create_app(dev, engine)) as test_client:  # client host "testclient"
        assert test_client.post("/api/auth/dev-login", json={}).status_code == 403


def test_me_and_settings_round_trip(client: TestClient, seed: Seed) -> None:
    me = client.get("/api/me").json()
    assert me["display_name"] == "Owner" and me["exam_date"] is None
    defaults = client.get("/api/settings").json()
    assert defaults["revision_intervals"] == [3, 7, 21, 60]
    assert defaults["show_outdated"] is False
    changed = {**defaults, "exam_date": "2027-05-02", "papers": [1, 4], "daily_pages": 60}
    assert client.put("/api/settings", json=changed).json()["papers"] == [1, 4]
    assert client.get("/api/me").json()["exam_date"] == "2027-05-02"
    assert client.get("/api/settings").json()["daily_pages"] == 60


def test_validation_errors_are_problems(client: TestClient) -> None:
    response = client.put("/api/settings", json={"papers": [7]})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error" and body["errors"]


def test_seed_loads(seed: Seed) -> None:
    assert {"mcq1", "mtp_q2a", "leftover", "outdated"} <= set(seed.items)
    assert "P1/M1/C1/U1/T1" in seed.concepts
