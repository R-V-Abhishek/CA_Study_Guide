"""Request dependencies every router uses: the DB session, the signed-in account, today.

Handlers commit their own writes (`db.commit()`); the session is closed after the request.
"""

from datetime import date
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from castudy.api.auth import Principal, authenticate
from castudy.api.context import OWNER_TIMEZONE as OWNER_TIMEZONE
from castudy.api.context import get_db as get_db
from castudy.api.context import get_today as get_today
from castudy.settings import Settings


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings_dep)]


def current_account(request: Request, db: Db, settings: AppSettings) -> Principal:
    return authenticate(request, db, settings)


CurrentAccount = Annotated[Principal, Depends(current_account)]


Today = Annotated[date, Depends(get_today)]
