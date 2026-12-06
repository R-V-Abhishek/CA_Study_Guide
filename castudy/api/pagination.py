"""Opaque keyset cursors: the last row's sort key, base64-encoded JSON."""

import base64
import json
from typing import Annotated, Any

from fastapi import Query

from castudy.api.problems import ApiError

Limit = Annotated[int, Query(ge=1, le=200, description="Page size")]
Cursor = Annotated[str | None, Query(description="next_cursor from the previous page")]
DEFAULT_LIMIT = 50


def encode_cursor(key: list[Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(key, default=str).encode()).decode()


def decode_cursor(cursor: str | None) -> list[Any] | None:
    if cursor is None:
        return None
    try:
        value = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ApiError(400, "bad_cursor", "the cursor is not valid") from exc
    if not isinstance(value, list):
        raise ApiError(400, "bad_cursor", "the cursor is not valid")
    return value
