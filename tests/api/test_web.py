"""F0 contract 6: the built web app served by `create_app`, and the F0 dev sign-in fixes."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.api.app import API_VERSION, create_app
from castudy.api.context import get_db
from castudy.api.deps import get_today
from castudy.db.models import Account
from castudy.settings import Settings
from tests.api.conftest import TODAY

HTML = {"accept": "text/html,application/xhtml+xml"}
INDEX = "<!doctype html><title>app</title><div id=root></div>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text(INDEX)
    (root / "assets" / "index-abc123.js").write_text("console.log(1)")
    (root / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("outside dist")
    return root


@pytest.fixture
def web(engine: Engine, api_settings: Settings, dist: Path) -> Iterator[TestClient]:
    app = create_app(api_settings.model_copy(update={"web_dist": dist}), engine)
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("path", ["/", "/library/123", "/settings", "/sign-in?return_to=/plan"])
def test_html_paths_get_the_app(web: TestClient, path: str) -> None:
    response = web.get(path, headers=HTML)
    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["content-type"].startswith("text/html")


def test_assets_are_immutable(web: TestClient) -> None:
    response = web.get("/assets/index-abc123.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    missing = web.get("/assets/nope.js")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")


def test_root_files_are_served(web: TestClient) -> None:
    response = web.get("/favicon.svg")
    assert response.status_code == 200 and response.text == "<svg/>"
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/api", "/api/x", "/api/library/123"])
def test_unknown_api_paths_stay_problems(web: TestClient, path: str) -> None:
    response = web.get(path, headers=HTML)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "not_found"


def test_non_html_requests_get_a_problem(web: TestClient) -> None:
    response = web.get("/library/123", headers={"accept": "application/json"})
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_paths_outside_dist_are_not_served(web: TestClient) -> None:
    response = web.get("/..%2fsecret.txt", headers=HTML)
    assert "outside dist" not in response.text


def test_api_routes_and_docs_still_win(web: TestClient) -> None:
    assert web.get("/api/me").json()["code"] == "session_expired"
    assert web.get("/api/docs", headers=HTML).status_code == 200
    assert web.get("/api/openapi.json").json()["info"]["version"] == API_VERSION


def test_no_dist_means_no_fallback(engine: Engine, api_settings: Settings, tmp_path: Path) -> None:
    app = create_app(api_settings.model_copy(update={"web_dist": tmp_path / "none"}), engine)
    with TestClient(app) as client:
        response = client.get("/library", headers=HTML)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_served_app_leaves_the_schema_unchanged(
    engine: Engine, api_settings: Settings, dist: Path
) -> None:
    plain = create_app(api_settings.model_copy(update={"web_dist": dist.parent / "none"}), engine)
    served = create_app(api_settings.model_copy(update={"web_dist": dist}), engine)
    assert plain.openapi() == served.openapi()


# --------------------------------------------------------------------------- dev sign-in


def test_dev_login_returns_today(anon: TestClient) -> None:
    me = anon.post("/api/auth/dev-login", json={"subject": "dev|today"}).json()
    assert me["today"] == TODAY.isoformat()


def test_dev_login_checks_origin(anon: TestClient) -> None:
    refused = anon.post(
        "/api/auth/dev-login", json={"subject": "dev|o"}, headers={"origin": "http://evil.test"}
    )
    assert (refused.status_code, refused.json()["code"]) == (403, "csrf_rejected")
    allowed = anon.post(
        "/api/auth/dev-login",
        json={"subject": "dev|o"},
        headers={"origin": "http://localhost:8000"},
    )
    assert allowed.status_code == 200


def test_dev_login_honours_extra_origins(engine: Engine, api_settings: Settings) -> None:
    vite = api_settings.model_copy(update={"allowed_origins": "http://localhost:5173"})
    app = create_app(vite, engine)
    app.dependency_overrides[get_today] = lambda: TODAY
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/dev-login", json={}, headers={"origin": "http://localhost:5173"}
        )
    assert response.status_code == 200


def test_dev_login_uses_the_request_session(app: FastAPI, engine: Engine) -> None:
    """B4 surprise: the dev sign-in committed in its own session, outside a rolled-back run."""
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    def rolled_back_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = rolled_back_db
    try:
        with TestClient(app) as client:
            assert client.post("/api/auth/dev-login", json={"subject": "dev|tx"}).status_code == 200
    finally:
        session.close()
        outer.rollback()
        connection.close()
    with Session(engine) as check:
        count = check.scalar(
            select(func.count()).select_from(Account).where(Account.auth_subject == "dev|tx")
        )
    assert count == 0
