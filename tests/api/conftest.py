"""API fixtures (B4 L0): an app on a fresh migrated database, a seed, and signed-in clients.

`client` is signed in through the dev sign-in and sends the CSRF header on every request.
Set CASTUDY_ROUTE_COVERAGE=1 to list routes no test exercised (exit criterion 2).
"""

import os
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.api.app import create_app
from castudy.api.auth import CSRF_HEADER
from castudy.api.deps import get_today
from castudy.settings import Settings
from castudy.testing.api import Seed, seed_library

EXERCISED: set[tuple[str, str]] = set()
TODAY = date(2026, 12, 7)  # a Monday


@pytest.fixture
def seed(engine: Engine) -> Seed:
    with Session(engine) as session:
        result = seed_library(session)
        session.commit()
    return result


@pytest.fixture
def api_settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        env="test",
        database_url=database_url,
        blob_root=tmp_path / "blobs",
        cache_root=tmp_path / "cache",
        inbox_root=tmp_path / "inbox",
    )


@pytest.fixture
def app(engine: Engine, api_settings: Settings) -> FastAPI:
    application = create_app(api_settings, engine)
    application.dependency_overrides[get_today] = lambda: TODAY

    @application.middleware("http")
    async def _record(request: Request, call_next: Callable[[Request], Any]) -> Response:
        response: Response = await call_next(request)
        route = request.scope.get("route")
        if isinstance(route, APIRoute):
            EXERCISED.add((request.method, route.path))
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


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if not os.environ.get("CASTUDY_ROUTE_COVERAGE"):
        return
    app = create_app(Settings(env="test"))
    routes = {
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    missing = sorted(routes - EXERCISED)
    terminalreporter.write_line(
        f"route coverage: {len(routes) - len(missing)}/{len(routes)} exercised"
    )
    for method, path in missing:
        terminalreporter.write_line(f"  not exercised: {method} {path}")
