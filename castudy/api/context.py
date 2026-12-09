"""Per-request providers with no auth dependency, so `auth` and `deps` can both use them."""

from collections.abc import Iterator
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy.orm import Session

OWNER_TIMEZONE = ZoneInfo("Asia/Kolkata")  # study days are the owner's calendar days


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_today() -> date:
    """The owner's calendar day. Tests override this dependency to pin the date."""
    return datetime.now(OWNER_TIMEZONE).date()
