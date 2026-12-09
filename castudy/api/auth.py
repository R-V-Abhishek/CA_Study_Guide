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

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import unquote, urlencode, urlsplit

import httpx
from authlib.jose import JsonWebKey, JsonWebToken
from authlib.jose.errors import JoseError
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from castudy.api.context import get_db, get_today
from castudy.api.problems import ApiError
from castudy.api.schemas import DevLoginIn, Me
from castudy.db.models import Account, AuthSession, LoginTransaction
from castudy.settings import Settings

SESSION_COOKIE = "castudy_session"
CSRF_HEADER = "X-CSRF-Token"
SESSION_DAYS = 7
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
LOGIN_COOKIE = "castudy_login"
LOGIN_TTL = timedelta(minutes=10)
IDLE_LIMIT = timedelta(hours=24)
LAST_SEEN_WRITE_INTERVAL = timedelta(minutes=5)
SCOPE = "openid email profile"

router = APIRouter(prefix="/auth", tags=["auth"])


def http_client() -> httpx.Client:
    """The HTTP client for provider calls (discovery, JWKS, token). Tests replace this."""
    return httpx.Client(timeout=10.0)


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
    if (
        row is None
        or row.revoked_at is not None
        or row.expires_at <= now
        or row.last_seen_at <= now - IDLE_LIMIT
    ):
        raise ApiError(401, "session_expired", "sign in again")
    account = db.get(Account, row.account_id)
    if account is None:
        raise ApiError(401, "session_expired", "sign in again")
    if request.method not in SAFE_METHODS:
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins(settings):
            raise ApiError(403, "csrf_rejected", "origin not allowed")
        supplied = request.headers.get(CSRF_HEADER, "")
        if not secrets.compare_digest(supplied.encode(), row.csrf_token.encode()):
            raise ApiError(403, "csrf_rejected", f"send {CSRF_HEADER}")
    if row.last_seen_at <= now - LAST_SEEN_WRITE_INTERVAL:
        row.last_seen_at = now
        db.commit()
    return Principal(account.id, account.display_name, account.email, row.csrf_token)


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def allowed_origins(settings: Settings) -> set[str]:
    origins = {_origin(settings.public_base_url)}
    if settings.env != "production":
        origins |= {o.strip().rstrip("/") for o in settings.allowed_origins.split(",") if o.strip()}
    return origins


def allowed_emails(settings: Settings) -> set[str]:
    return {e.strip().lower() for e in settings.auth_allowed_emails.split(",") if e.strip()}


def validate_auth_configuration(settings: Settings) -> None:
    """Fail fast at start-up when production auth is misconfigured."""
    if settings.env != "production":
        return
    problems = []
    if not (settings.oidc_issuer and settings.oidc_client_id and settings.oidc_redirect_uri):
        problems.append("OIDC issuer, client id and redirect URI are required")
    if not settings.oidc_client_secret.get_secret_value():
        problems.append("OIDC client secret is required")
    for name, value in (
        ("oidc_issuer", settings.oidc_issuer),
        ("oidc_redirect_uri", settings.oidc_redirect_uri),
        ("public_base_url", settings.public_base_url),
    ):
        if not value.startswith("https://"):
            problems.append(f"{name} must be https")
    if not allowed_emails(settings):
        problems.append("auth_allowed_emails must list at least one email")
    if problems:
        raise RuntimeError("invalid production auth configuration: " + "; ".join(problems))


def local_return_to(path: str) -> str:
    """Only same-site paths may be a post-login destination (no open redirects)."""
    decoded = path
    for _ in range(3):
        decoded = unquote(decoded)
    if (
        not decoded.startswith("/")
        or decoded.startswith("//")
        or "\\" in decoded
        or any(ord(char) < 32 for char in decoded)
    ):
        raise ApiError(400, "invalid_return_to", "return_to must be a local path")
    parsed = urlsplit(decoded)
    if parsed.scheme or parsed.netloc or parsed.path.startswith("/api/auth/"):
        raise ApiError(400, "invalid_return_to", "return_to must be a local path")
    return path


def _deleted(result: Any) -> int:
    count: int = result.rowcount
    return count


def prune_auth_tables(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Delete spent login transactions and long-dead sessions; live sessions are never touched."""
    now = now or utcnow()
    transactions = _deleted(
        db.execute(
            delete(LoginTransaction).where(LoginTransaction.expires_at < now - timedelta(days=1))
        )
    )
    cutoff = now - timedelta(days=30)
    sessions = _deleted(
        db.execute(
            delete(AuthSession).where(
                (AuthSession.revoked_at < cutoff) | (AuthSession.expires_at < cutoff)
            )
        )
    )
    db.commit()
    return {"login_transactions": transactions, "sessions": sessions}


def me_for(account: Account, csrf_token: str, today: date) -> Me:
    return Me(
        account_id=account.id,
        display_name=account.display_name,
        email=account.email,
        exam_date=account.exam_date,
        today=today,
        csrf_token=csrf_token,
    )


def _dev_login_allowed(request: Request, settings: Settings) -> bool:
    if settings.env == "production":
        return False
    host = request.client.host if request.client else ""
    return host in LOOPBACK or (settings.env == "test" and host == "testclient")


@router.post("/dev-login", response_model=Me, summary="Dev-only sign-in (never in production)")
def dev_login(
    body: DevLoginIn,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    today: Annotated[date, Depends(get_today)],
) -> Me:
    """Sign in without Auth0, in the request's DB session (so a test transaction covers it).

    Loopback only, never in production, and the same Origin check as every other write: the
    Vite proxy makes browser requests look local, so the Origin is what tells them apart.
    """
    settings: Settings = request.app.state.settings
    if not _dev_login_allowed(request, settings):
        raise ApiError(403, "dev_login_refused", "the dev sign-in is disabled here")
    origin = request.headers.get("origin")
    if origin is not None and origin not in allowed_origins(settings):
        raise ApiError(403, "csrf_rejected", "origin not allowed")
    account = db.scalar(select(Account).where(Account.auth_subject == body.subject))
    if account is None:
        account = Account(auth_subject=body.subject, display_name=body.display_name)
        db.add(account)
        db.flush()
    token, row = create_session(db, account.id)
    me = me_for(account, row.csrf_token, today)
    db.commit()
    set_session_cookie(response, token, settings)
    return me


def _discovery(settings: Settings) -> dict[str, Any]:
    if not (settings.oidc_issuer and settings.oidc_client_id):
        raise ApiError(503, "auth_not_configured", "the identity provider is not configured")
    url = settings.oidc_issuer.rstrip("/") + "/.well-known/openid-configuration"
    try:
        with http_client() as client:
            response = client.get(url)
            response.raise_for_status()
            doc: dict[str, Any] = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ApiError(502, "provider_unavailable", "identity provider discovery failed") from exc
    return doc


@router.get(
    "/login",
    status_code=302,
    response_class=Response,
    responses={302: {"description": "Redirect to the identity provider"}},
    summary="Start the Auth0 sign-in",
)
def login(request: Request, return_to: str = "/") -> Response:
    settings: Settings = request.app.state.settings
    destination = local_return_to(return_to)
    meta = _discovery(settings)
    state = secrets.token_urlsafe(32)
    browser = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    with Session(request.app.state.engine) as db:
        db.add(
            LoginTransaction(
                state_hash=hash_token(state),
                browser_hash=hash_token(browser),
                nonce=nonce,
                code_verifier=verifier,
                return_to=destination,
                expires_at=utcnow() + LOGIN_TTL,
            )
        )
        db.commit()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.oidc_client_id,
            "redirect_uri": settings.oidc_redirect_uri,
            "scope": SCOPE,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge.rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
    )
    response = Response(
        status_code=302, headers={"Location": f"{meta['authorization_endpoint']}?{query}"}
    )
    response.set_cookie(
        LOGIN_COOKIE,
        browser,
        max_age=int(LOGIN_TTL.total_seconds()),
        httponly=True,
        secure=settings.env == "production",
        samesite="lax",
        path="/api/auth",
    )
    return response


def _verified_claims(
    settings: Settings, meta: dict[str, Any], tx: LoginTransaction, code: str
) -> dict[str, Any]:
    try:
        with http_client() as client:
            token_response = client.post(
                meta["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.oidc_redirect_uri,
                    "client_id": settings.oidc_client_id,
                    "client_secret": settings.oidc_client_secret.get_secret_value(),
                    "code_verifier": tx.code_verifier,
                },
            )
            token_response.raise_for_status()
            id_token = token_response.json()["id_token"]
            jwks = client.get(meta["jwks_uri"])
            jwks.raise_for_status()
            key_set = JsonWebKey.import_key_set(jwks.json())
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise ApiError(502, "provider_unavailable", "token exchange failed") from exc
    try:
        claims = JsonWebToken(["RS256"]).decode(
            id_token,
            key_set,
            claims_options={
                "iss": {"essential": True, "value": meta["issuer"]},
                "aud": {"essential": True, "value": settings.oidc_client_id},
                "exp": {"essential": True},
                "sub": {"essential": True},
                "nonce": {"essential": True, "value": tx.nonce},
            },
        )
        claims.validate()
    except (JoseError, ValueError) as exc:
        raise ApiError(400, "invalid_id_token", "the identity token was rejected") from exc
    return dict(claims)


@router.get(
    "/callback",
    status_code=302,
    response_class=Response,
    responses={302: {"description": "Signed in; redirect to return_to"}},
    summary="Auth0 redirect target",
)
def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Response:
    settings: Settings = request.app.state.settings
    if error:
        raise ApiError(400, "provider_error", f"the identity provider returned {error}")
    browser = request.cookies.get(LOGIN_COOKIE)
    if not (code and state and browser):
        raise ApiError(400, "invalid_login", "the sign-in request is incomplete")
    now = utcnow()
    with Session(request.app.state.engine) as db:
        tx = db.get(LoginTransaction, hash_token(state))
        if (
            tx is None
            or tx.consumed_at is not None
            or tx.expires_at <= now
            or not secrets.compare_digest(tx.browser_hash, hash_token(browser))
        ):
            raise ApiError(400, "invalid_login", "the sign-in request is invalid or expired")
        tx.consumed_at = now  # single use, even if the rest fails
        db.commit()
        claims = _verified_claims(settings, _discovery(settings), tx, code)
        email = str(claims.get("email", "")).lower()
        if not claims.get("email_verified") or email not in allowed_emails(settings):
            raise ApiError(403, "not_allowed", "this account may not sign in")
        subject = str(claims["sub"])
        account = db.scalar(select(Account).where(Account.auth_subject == subject))
        if account is None:
            account = Account(
                auth_subject=subject, display_name=str(claims.get("name") or email), email=email
            )
            db.add(account)
            db.flush()
        elif account.email != email:
            account.email = email
        token, _row = create_session(db, account.id)
        destination = tx.return_to
        db.commit()
    response = Response(status_code=302, headers={"Location": destination})
    set_session_cookie(response, token, settings)
    response.delete_cookie(LOGIN_COOKIE, path="/api/auth")
    return response


@router.post("/logout", status_code=204, response_class=Response, summary="Sign out")
def logout(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    with Session(request.app.state.engine) as db:
        authenticate(request, db, settings)
        row = db.get(AuthSession, hash_token(request.cookies[SESSION_COOKIE]))
        if row is not None:
            row.revoked_at = utcnow()
            db.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
