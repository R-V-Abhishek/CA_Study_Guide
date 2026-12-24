"""The FastAPI application. Every resource is JSON under `/api` (B4 contract 1)."""

from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine, create_engine

from castudy.api import (
    analysis,
    attention,
    auth,
    exam_links,
    examiner,
    health,
    library,
    notes,
    practice,
    problems,
    session,
    sheets,
    study,
    web,
)
from castudy.api.logs import install_access_log_filter
from castudy.settings import Settings, get_settings

API_VERSION = "1.7.0"  # bump with every contract change; the snapshot test enforces it
ROUTERS = (
    health.router,
    auth.router,
    session.router,
    library.router,
    practice.router,
    attention.router,
    notes.router,
    study.router,
    analysis.router,
    exam_links.router,
    examiner.router,
    sheets.router,
)


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    auth.validate_auth_configuration(settings)
    install_access_log_filter()
    app = FastAPI(
        title="CA Study Guide 2.0",
        version=API_VERSION,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs" if settings.env != "production" else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine or create_engine(settings.database_url, pool_pre_ping=True)
    problems.install(app)
    for router in ROUTERS:
        app.include_router(router, prefix="/api", responses=problems.PROBLEM_RESPONSES)
    _document_problems(app)
    web.install(app, settings.web_dist)  # last: its fallback must not shadow API routes
    return app


def _document_problems(app: FastAPI) -> None:
    generate = app.openapi  # FastAPI's cached generator; the rewrite is idempotent

    def openapi() -> dict[str, Any]:
        return problems.declare_problem_media_type(generate())

    app.openapi = openapi  # type: ignore[method-assign]
