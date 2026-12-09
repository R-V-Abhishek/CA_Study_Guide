"""Serve the built web app (F0 contract 6) from the same process and origin as the API.

When `<web_dist>/index.html` exists:
- `/assets/*` (content-hashed by Vite) is served with an immutable one-year cache header;
- other files at the dist root (e.g. `favicon.svg`) are served as they are, `no-cache`;
- any other `GET`/`HEAD` outside `/api` that accepts `text/html` gets `index.html` (`no-cache`),
  so the client router handles deep links such as `/library/123`;
- unknown `/api/*` paths, and non-HTML requests, still get the 404 problem.
"""

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from castudy.api.problems import not_found

IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"


class ImmutableAssets(StaticFiles):
    """`StaticFiles` sends no Cache-Control; Vite's hashed file names make them immutable."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = IMMUTABLE
        return response


def install(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.is_file():
        return
    root = dist.resolve()
    if (root / "assets").is_dir():
        app.mount("/assets", ImmutableAssets(directory=root / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web_app(path: str, request: Request) -> Response:
        if path == "api" or path.startswith("api/"):
            raise not_found("route", "/" + path)
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate, headers={"Cache-Control": NO_CACHE})
        if "text/html" not in request.headers.get("accept", ""):
            raise not_found("route", "/" + path)
        return FileResponse(root / "index.html", headers={"Cache-Control": NO_CACHE})
