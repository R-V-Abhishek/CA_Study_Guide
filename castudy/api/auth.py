"""Sign-in: opaque, revocable session cookies with a CSRF token (ported from v1 `auth.py`).

L0 provides the session model, `authenticate` and the dev sign-in. Lane D owns this file
from here: the Auth0 OIDC login/callback (authorization code + PKCE, `login_transaction`),
logout, origin checks, idle expiry and pruning.

Contract (frozen):
- cookie `castudy_session` holds an opaque token; only its SHA-256 is stored.
- every non-GET request sends `X-CSRF-Token` equal to `Me.csrf_token`.
- no session -> 401 `session_expired`; bad CSRF -> 403 `csrf_rejected`.
- `POST /api/auth/dev-login` works only outside production and only from loopback clients
  (and the in-process test client when `env == "test"`).
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.api.problems import ApiError, not_implemented
from castudy.api.schemas import DevLoginIn, Me
from castudy.db.models import Account, AuthSession
from castudy.settings import Settings

SESSION_COOKIE = "castudy_session"
CSRF_HEADER = "X-CSRF-Token"
SESSION_DAYS = 7
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})

router = APIRouter(prefix="/auth", tags=["auth"])


@dataclass(frozen=True)
class Principal:
    id: int
    display_name: str
    email: str | None
    csrf_token: str


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, account_id: int) -> tuple[str, AuthSession]:
    """A new session row and its cookie token; the caller commits."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    row = AuthSession(
        token_hash=hash_token(token),
        account_id=account_id,
        csrf_token=secrets.token_urlsafe(32),
        created_at=now,
        expires_at=now + timedelta(days=SESSION_DAYS),
        last_seen_at=now,
    )
    db.add(row)
    db.flush()
    return token, row


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=settings.env == "production",
        samesite="lax",
        path="/",
    )


def authenticate(request: Request, db: Session, settings: Settings) -> Principal:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "session_expired", "sign in first")
    row = db.get(AuthSession, hash_token(token))
    now = utcnow()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise ApiError(401, "session_expired", "sign in again")
    account = db.get(Account, row.account_id)
    if account is None:
        raise ApiError(401, "session_expired", "sign in again")
    if request.method not in SAFE_METHODS:
        supplied = request.headers.get(CSRF_HEADER, "")
        if not secrets.compare_digest(supplied.encode(), row.csrf_token.encode()):
            raise ApiError(403, "csrf_rejected", f"send {CSRF_HEADER}")
    return Principal(account.id, account.display_name, account.email, row.csrf_token)


def me_for(account: Account, csrf_token: str) -> Me:
    return Me(
        account_id=account.id,
        display_name=account.display_name,
        email=account.email,
        exam_date=account.exam_date,
        csrf_token=csrf_token,
    )


def _dev_login_allowed(request: Request, settings: Settings) -> bool:
    if settings.env == "production":
        return False
    host = request.client.host if request.client else ""
    return host in LOOPBACK or (settings.env == "test" and host == "testclient")


@router.post("/dev-login", response_model=Me, summary="Dev-only sign-in (never in production)")
def dev_login(body: DevLoginIn, request: Request, response: Response) -> Me:
    settings: Settings = request.app.state.settings
    if not _dev_login_allowed(request, settings):
        raise ApiError(403, "dev_login_refused", "the dev sign-in is disabled here")
    with Session(request.app.state.engine) as db:
        account = db.scalar(select(Account).where(Account.auth_subject == body.subject))
        if account is None:
            account = Account(auth_subject=body.subject, display_name=body.display_name)
            db.add(account)
            db.flush()
        token, row = create_session(db, account.id)
        me = me_for(account, row.csrf_token)
        db.commit()
    set_session_cookie(response, token, settings)
    return me


@router.get(
    "/login",
    status_code=302,
    response_class=Response,
    responses={302: {"description": "Redirect to the identity provider"}},
    summary="Start the Auth0 sign-in",
)
def login(return_to: str = "/") -> Response:
    raise not_implemented()


@router.get(
    "/callback",
    status_code=302,
    response_class=Response,
    responses={302: {"description": "Signed in; redirect to return_to"}},
    summary="Auth0 redirect target",
)
def callback(
    code: str | None = None, state: str | None = None, error: str | None = None
) -> Response:
    raise not_implemented()


@router.post("/logout", status_code=204, response_class=Response, summary="Sign out")
def logout() -> Response:
    raise not_implemented()
