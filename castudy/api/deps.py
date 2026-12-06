"""Request dependencies every router uses: the DB session, the signed-in account, today.

Handlers commit their own writes (`db.commit()`); the session is closed after the request.
"""

from collections.abc import Iterator
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from castudy.api.auth import Principal, authenticate
from castudy.settings import Settings

OWNER_TIMEZONE = ZoneInfo("Asia/Kolkata")  # study days are the owner's calendar days


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings_dep)]


def current_account(request: Request, db: Db, settings: AppSettings) -> Principal:
    return authenticate(request, db, settings)


CurrentAccount = Annotated[Principal, Depends(current_account)]


def get_today() -> date:
    """The owner's calendar day. Tests override this dependency to pin the date."""
    return datetime.now(OWNER_TIMEZONE).date()


Today = Annotated[date, Depends(get_today)]
