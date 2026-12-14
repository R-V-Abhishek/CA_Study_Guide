"""API fixtures (B4 L0): an app on a fresh migrated database, a seed, and signed-in clients.

`client` is signed in through the dev sign-in and sends the CSRF header on every request.
Set CASTUDY_ROUTE_COVERAGE=1 to list routes no test exercised (exit criterion 2).
"""

import os
import re
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.api.app import create_app
from castudy.api.auth import CSRF_HEADER
from castudy.api.deps import get_today
from castudy.settings import Settings
from castudy.testing.api import EXERCISED, Seed, seed_library

TODAY = date(2026, 12, 7)  # a Monday


@pytest.fixture
def seed(engine: Engine) -> Seed:
    with Session(engine) as session:
        result = seed_library(session)
        session.commit()
    return result


@pytest.fixture(autouse=True)
def _hermetic_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read CASTUDY_* variables even without .env; a developer's shell must not leak in."""
    for name in list(os.environ):
        if name.startswith("CASTUDY_") and name != "CASTUDY_ROUTE_COVERAGE":
            monkeypatch.delenv(name)


@pytest.fixture
def api_settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,  # tests never read the developer's .env (it may hold real OIDC values)
        env="test",
        database_url=database_url,
        blob_root=tmp_path / "blobs",
        cache_root=tmp_path / "cache",
        inbox_root=tmp_path / "inbox",
    )


@pytest.fixture
def app(engine: Engine, api_settings: Settings) -> FastAPI:
    application = record_routes(create_app(api_settings, engine))
    application.dependency_overrides[get_today] = lambda: TODAY
    return application


def record_routes(application: FastAPI) -> FastAPI:
    """Record every request path for the route-coverage report."""

    @application.middleware("http")
    async def _record(request: Request, call_next: Callable[[Request], Any]) -> Response:
        response: Response = await call_next(request)
        EXERCISED.add((request.method, request.url.path))
        return response

    return application


@pytest.fixture
def anon(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def sign_in(test_client: TestClient, subject: str = "dev|owner") -> dict[str, Any]:
    response = test_client.post("/api/auth/dev-login", json={"subject": subject})
    assert response.status_code == 200, response.text
    me: dict[str, Any] = response.json()
    test_client.headers[CSRF_HEADER] = me["csrf_token"]
    return me


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        sign_in(test_client)
        yield test_client


def api_routes(app: FastAPI) -> list[tuple[str, str]]:
    """(METHOD, path template) for every operation in the served OpenAPI schema."""
    return sorted(
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    )


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if not os.environ.get("CASTUDY_ROUTE_COVERAGE"):
        return
    routes = api_routes(create_app(Settings(env="test")))

    def hit(method: str, template: str) -> bool:
        pattern = re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", template) + "$")
        return any(m == method and pattern.match(path) for m, path in EXERCISED)

    missing = [(m, t) for m, t in routes if not hit(m, t)]
    terminalreporter.write_line(
        f"route coverage: {len(routes) - len(missing)}/{len(routes)} exercised"
    )
    for method, path in missing:
        terminalreporter.write_line(f"  not exercised: {method} {path}")
