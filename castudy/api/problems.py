"""One error shape for every response (`schemas.Problem`)."""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from castudy.api.schemas import FieldError, Problem

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_RESPONSES: dict[int | str, dict[str, object]] = {
    "4XX": {"model": Problem, "description": "Client error"},
    422: {"model": Problem, "description": "Validation error"},
}


class ApiError(Exception):
    """Raise from a handler to answer with a Problem."""

    def __init__(self, status: int, code: str, detail: str | None = None) -> None:
        super().__init__(detail or code)
        self.status = status
        self.code = code
        self.detail = detail


def not_found(what: str, ident: object) -> ApiError:
    return ApiError(404, "not_found", f"{what} {ident} not found")


def not_implemented() -> ApiError:
    return ApiError(501, "not_implemented", "this endpoint is not built yet")


def _problem(
    status: int, code: str, detail: str | None, errors: list[FieldError] | None = None
) -> JSONResponse:
    body = Problem(
        title=HTTPStatus(status).phrase, status=status, code=code, detail=detail, errors=errors
    )
    return JSONResponse(
        jsonable_encoder(body, exclude_none=True),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return _problem(exc.status, exc.code, exc.detail)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = exc.detail if isinstance(exc.detail, str) else "error"
        return _problem(exc.status_code, code.replace(" ", "_").lower(), None)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(
                loc=list(e.get("loc", ())), msg=str(e.get("msg", "")), type=str(e.get("type", ""))
            )
            for e in exc.errors()
        ]
        return _problem(422, "validation_error", "the request is not valid", errors)


def declare_problem_media_type(schema: dict[str, Any]) -> dict[str, Any]:
    """Document error responses as `application/problem+json`, the type they are sent with.

    FastAPI files additional responses under the route's media type (`application/json`);
    this moves every 4XX/5XX/422 entry that references `Problem` to the problem media type.
    """
    for operations in schema.get("paths", {}).values():
        for operation in operations.values():
            for status, response in operation.get("responses", {}).items():
                if not (status.startswith(("4", "5"))):
                    continue
                content = response.get("content", {})
                body = content.pop("application/json", None)
                if body is not None:
                    content[PROBLEM_MEDIA_TYPE] = body
    return schema
