"""The frozen API contract (B4 L0): snapshot, auth on every route, problems, session."""

import json
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from castudy.api.app import create_app
from castudy.api.auth import CSRF_HEADER
from castudy.settings import Settings
from castudy.testing.api import Seed
from tests.api.conftest import TODAY, api_routes

SNAPSHOT = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"
PUBLIC = {
    ("POST", "/api/auth/dev-login"),
    ("GET", "/api/auth/login"),
    ("GET", "/api/auth/callback"),
    ("GET", "/api/ready"),  # D1: the container health check; reveals versions only
}


def render_schema(app: FastAPI) -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def test_served_schema_matches_snapshot() -> None:
    served = render_schema(create_app(Settings(env="test")))
    assert SNAPSHOT.read_text() == served, "run `uv run caf2 api-schema --write` (integrator)"


def test_every_route_requires_a_session(anon: TestClient, app: FastAPI) -> None:
    routes = api_routes(app)
    assert len(routes) >= 40
    for method, path in routes:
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
            responses = operation["responses"]
            assert "4XX" in responses, (method, path)
            for status in [s for s in responses if s.startswith("4")]:
                content = responses[status]["content"]
                assert list(content) == ["application/problem+json"], (method, path, status)
                ref = content["application/problem+json"]["schema"]["$ref"]
                assert ref.endswith("/Problem"), (method, path, status)


def test_problem_field_errors_are_typed(app: FastAPI) -> None:
    schemas = app.openapi()["components"]["schemas"]
    errors = schemas["Problem"]["properties"]["errors"]
    item = errors["anyOf"][0]["items"]
    assert item["$ref"].endswith("/FieldError")
    assert set(schemas["FieldError"]["required"]) == {"loc", "msg", "type"}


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
    assert me["today"] == TODAY.isoformat()  # the owner's day, from get_today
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
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "validation_error" and body["errors"]
    for error in body["errors"]:
        assert set(error) == {"loc", "msg", "type"}
        assert error["loc"][0] == "body" and isinstance(error["msg"], str)


def test_field_error_points_at_the_field(client: TestClient) -> None:
    defaults = client.get("/api/settings").json()
    response = client.put("/api/settings", json={**defaults, "hours_per_week": 0})
    assert response.status_code == 422
    assert [e["loc"] for e in response.json()["errors"]] == [["body", "hours_per_week"]]


def test_seed_loads(seed: Seed) -> None:
    assert {"mcq1", "mtp_q2a", "leftover", "outdated"} <= set(seed.items)
    assert "P1/M1/C1/U1/T1" in seed.concepts


def test_unbuilt_analysis_answers_501(client: TestClient) -> None:
    """L0 stubs: a route a lane has not filled yet answers 501 not_built, never 500."""
    for path in ("/api/analysis/papers/2/slots", "/api/items/1/exam-links"):
        response = client.get(path)
        assert response.status_code in (200, 404, 501), path
        if response.status_code == 501:
            assert response.json()["code"] == "not_built"
