"""Auth (B4 lane D): sessions, CSRF/Origin, the Auth0 flow against a mocked provider."""

import time
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from authlib.jose import JsonWebKey, jwt
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.api import auth
from castudy.api.app import create_app
from castudy.api.auth import CSRF_HEADER, SESSION_COOKIE, hash_token, prune_auth_tables, utcnow
from castudy.db.models import Account, AuthSession, LoginTransaction
from castudy.settings import Settings
from tests.api.conftest import record_routes, sign_in

ISSUER = "https://tenant.example.test/"
CLIENT_ID = "client-1"
REDIRECT = "http://localhost:8000/api/auth/callback"
OWNER_EMAIL = "owner@example.test"


class Provider:
    """A minimal OIDC provider served through httpx.MockTransport."""

    def __init__(self) -> None:
        self.key = JsonWebKey.generate_key("RSA", 2048, is_private=True, options={"kid": "k1"})
        self.nonce = ""
        self.claims: dict[str, Any] = {}
        self.token_requests: list[dict[str, list[str]]] = []

    def id_token(self) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": "auth0|owner",
            "exp": now + 300,
            "iat": now,
            "nonce": self.nonce,
            "email": OWNER_EMAIL,
            "email_verified": True,
            "name": "Owner",
            **self.claims,
        }
        return jwt.encode({"alg": "RS256", "kid": "k1"}, claims, self.key).decode()

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}authorize",
                    "token_endpoint": f"{ISSUER}oauth/token",
                    "jwks_uri": f"{ISSUER}.well-known/jwks.json",
                },
            )
        if path == "/.well-known/jwks.json":
            return httpx.Response(200, json={"keys": [self.key.as_dict(is_private=False)]})
        if path == "/oauth/token":
            self.token_requests.append(parse_qs(request.content.decode()))
            return httpx.Response(200, json={"id_token": self.id_token(), "access_token": "x"})
        return httpx.Response(404)


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> Provider:
    mock = Provider()
    monkeypatch.setattr(
        auth, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(mock.handle))
    )
    return mock


@pytest.fixture
def oidc_settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        env="test",
        database_url=database_url,
        blob_root=tmp_path / "blobs",
        cache_root=tmp_path / "cache",
        inbox_root=tmp_path / "inbox",
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_client_secret="s3cret",  # type: ignore[arg-type]
        oidc_redirect_uri=REDIRECT,
        auth_allowed_emails="Owner@Example.test, other@example.test",
    )


@pytest.fixture
def web(engine: Engine, oidc_settings: Settings) -> Iterator[TestClient]:
    with TestClient(record_routes(create_app(oidc_settings, engine))) as test_client:
        yield test_client


def start(web: TestClient, provider: Provider, return_to: str = "/study") -> str:
    response = web.get("/api/auth/login", params={"return_to": return_to}, follow_redirects=False)
    assert response.status_code == 302
    query = parse_qs(urlsplit(response.headers["location"]).query)
    provider.nonce = query["nonce"][0]
    assert query["code_challenge_method"] == ["S256"]
    assert query["client_id"] == [CLIENT_ID]
    assert response.headers["location"].startswith(f"{ISSUER}authorize?")
    return query["state"][0]


def finish(web: TestClient, state: str, **params: str) -> httpx.Response:
    return web.get(
        "/api/auth/callback",
        params={"code": "c1", "state": state, **params},
        follow_redirects=False,
    )


def test_full_flow_signs_in(web: TestClient, provider: Provider, engine: Engine) -> None:
    state = start(web, provider)
    response = finish(web, state)
    assert response.status_code == 302
    assert response.headers["location"] == "/study"
    form = provider.token_requests[0]
    assert form["code_verifier"] and form["client_secret"] == ["s3cret"]
    me = web.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == OWNER_EMAIL
    with Session(engine) as db:
        account = db.scalar(select(Account).where(Account.auth_subject == "auth0|owner"))
        assert account is not None and account.display_name == "Owner"
    # a second sign-in reuses the account
    finish(web, start(web, provider))
    with Session(engine) as db:
        assert (
            len(db.scalars(select(Account).where(Account.auth_subject == "auth0|owner")).all()) == 1
        )


def test_replayed_state_rejected(web: TestClient, provider: Provider) -> None:
    state = start(web, provider)
    assert finish(web, state).status_code == 302
    web.cookies.set("castudy_login", web.cookies.get("castudy_login") or "x", path="/api/auth")
    assert finish(web, state).status_code == 400


@pytest.mark.parametrize(
    ("claims", "status", "code"),
    [
        ({"nonce": "wrong"}, 400, "invalid_id_token"),
        ({"aud": "someone-else"}, 400, "invalid_id_token"),
        ({"iss": "https://evil.example.test/"}, 400, "invalid_id_token"),
        ({"exp": 1}, 400, "invalid_id_token"),
        ({"email_verified": False}, 403, "not_allowed"),
        ({"email": "stranger@example.test"}, 403, "not_allowed"),
    ],
)
def test_bad_id_token_refused(
    web: TestClient, provider: Provider, claims: dict[str, Any], status: int, code: str
) -> None:
    state = start(web, provider)
    provider.claims = claims
    response = finish(web, state)
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert web.get("/api/me").status_code == 401


def test_wrong_state_and_missing_browser_cookie(web: TestClient, provider: Provider) -> None:
    state = start(web, provider)
    assert finish(web, "nope").status_code == 400
    web.cookies.clear()
    assert finish(web, state).status_code == 400


def test_other_browser_cookie_rejected(web: TestClient, provider: Provider) -> None:
    state = start(web, provider)
    web.cookies.clear()
    web.cookies.set("castudy_login", "attacker", path="/api/auth")
    assert finish(web, state).status_code == 400


def test_expired_transaction_rejected(web: TestClient, provider: Provider, engine: Engine) -> None:
    state = start(web, provider)
    with Session(engine) as db:
        tx = db.get(LoginTransaction, hash_token(state))
        assert tx is not None
        tx.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert finish(web, state).status_code == 400


def test_provider_error_is_a_problem(web: TestClient) -> None:
    response = web.get("/api/auth/callback", params={"error": "access_denied"})
    assert response.status_code == 400
    assert response.json()["code"] == "provider_error"


@pytest.mark.parametrize("bad", ["https://evil.example.test", "//evil.example.test", "/\\evil"])
def test_login_rejects_open_redirect(web: TestClient, provider: Provider, bad: str) -> None:
    response = web.get("/api/auth/login", params={"return_to": bad}, follow_redirects=False)
    assert response.status_code == 400


def test_login_unconfigured(anon: TestClient) -> None:
    assert anon.get("/api/auth/login", follow_redirects=False).status_code == 503


def test_logout_revokes_session(app: Any, engine: Engine) -> None:
    with TestClient(app) as test_client:
        sign_in(test_client)
        token = test_client.cookies[SESSION_COOKIE]
        assert test_client.post("/api/auth/logout").status_code == 204
        with Session(engine) as db:
            row = db.get(AuthSession, hash_token(token))
            assert row is not None and row.revoked_at is not None
        test_client.cookies.set(SESSION_COOKIE, token)
        assert test_client.get("/api/me").status_code == 401


def test_logout_needs_session_and_csrf(anon: TestClient) -> None:
    assert anon.post("/api/auth/logout").status_code == 401
    sign_in(anon)
    del anon.headers[CSRF_HEADER]
    response = anon.post("/api/auth/logout")
    assert (response.status_code, response.json()["code"]) == (403, "csrf_rejected")


def test_origin_check(client: TestClient) -> None:
    bad = client.post("/api/auth/logout", headers={"Origin": "https://evil.example.test"})
    assert (bad.status_code, bad.json()["code"]) == (403, "csrf_rejected")
    ok = client.post("/api/auth/logout", headers={"Origin": "http://localhost:8000"})
    assert ok.status_code == 204


def test_extra_origins_only_outside_production() -> None:
    dev = Settings(env="development", allowed_origins="http://localhost:5173")
    prod = Settings(env="production", allowed_origins="http://localhost:5173")
    assert "http://localhost:5173" in auth.allowed_origins(dev)
    assert "http://localhost:5173" not in auth.allowed_origins(prod)


def _session_row(engine: Engine, client: TestClient) -> str:
    return hash_token(client.cookies[SESSION_COOKIE])


def test_expired_revoked_and_idle_sessions(client: TestClient, engine: Engine) -> None:
    key = _session_row(engine, client)
    for field, delta in (
        ("expires_at", -timedelta(seconds=1)),
        ("revoked_at", timedelta(0)),
        ("last_seen_at", -timedelta(hours=25)),
    ):
        with Session(engine) as db:
            row = db.get(AuthSession, key)
            assert row is not None
            fresh = utcnow()
            row.expires_at = fresh + timedelta(days=1)
            row.revoked_at = None
            row.last_seen_at = fresh
            setattr(row, field, fresh + delta)
            db.commit()
        response = client.get("/api/me")
        assert (response.status_code, response.json()["code"]) == (401, "session_expired"), field


def test_last_seen_written_at_most_every_five_minutes(client: TestClient, engine: Engine) -> None:
    key = _session_row(engine, client)
    with Session(engine) as db:
        row = db.get(AuthSession, key)
        assert row is not None
        recent = utcnow() - timedelta(minutes=2)
        row.last_seen_at = recent
        db.commit()
    client.get("/api/me")
    with Session(engine) as db:
        row = db.get(AuthSession, key)
        assert row is not None and row.last_seen_at == recent
        row.last_seen_at = utcnow() - timedelta(minutes=10)
        db.commit()
    client.get("/api/me")
    with Session(engine) as db:
        row = db.get(AuthSession, key)
        assert row is not None and row.last_seen_at > utcnow() - timedelta(minutes=1)


def test_dev_login_refused_in_production(engine: Engine, oidc_settings: Settings) -> None:
    prod = oidc_settings.model_copy(
        update={
            "env": "production",
            "public_base_url": "https://study.example.test",
            "oidc_redirect_uri": "https://study.example.test/api/auth/callback",
        }
    )
    with TestClient(create_app(prod, engine), client=("127.0.0.1", 1)) as test_client:
        response = test_client.post("/api/auth/dev-login", json={"subject": "dev|x"})
        assert (response.status_code, response.json()["code"]) == (403, "dev_login_refused")


def test_dev_login_refused_from_remote_client(engine: Engine, oidc_settings: Settings) -> None:
    dev = oidc_settings.model_copy(update={"env": "development"})
    with TestClient(create_app(dev, engine), client=("203.0.113.9", 1)) as test_client:
        assert test_client.post("/api/auth/dev-login", json={"subject": "d"}).status_code == 403


def test_prune_auth_tables(engine: Engine, seed: object) -> None:
    now = utcnow()
    with Session(engine) as db:
        account = Account(auth_subject="p|1", display_name="P")
        db.add(account)
        db.flush()
        for name, expires, revoked in (
            ("old-expired", now - timedelta(days=31), None),
            ("old-revoked", now + timedelta(days=1), now - timedelta(days=31)),
            ("live", now + timedelta(days=1), None),
            ("recent-expired", now - timedelta(days=1), None),
        ):
            db.add(
                AuthSession(
                    token_hash=hash_token(name),
                    account_id=account.id,
                    csrf_token="c",
                    created_at=now - timedelta(days=40),
                    expires_at=expires,
                    last_seen_at=now,
                    revoked_at=revoked,
                )
            )
        for name, expires in (("tx-old", now - timedelta(days=2)), ("tx-new", now)):
            db.add(
                LoginTransaction(
                    state_hash=hash_token(name),
                    browser_hash="b",
                    nonce="n",
                    code_verifier="v",
                    return_to="/",
                    expires_at=expires,
                )
            )
        db.commit()
        counts = prune_auth_tables(db, now)
        assert counts == {"login_transactions": 1, "sessions": 2}
        left = {r.token_hash for r in db.scalars(select(AuthSession))}
        assert left == {hash_token("live"), hash_token("recent-expired")}


def _prod(**over: Any) -> Settings:
    base: dict[str, Any] = {
        "env": "production",
        "public_base_url": "https://study.example.test",
        "oidc_issuer": ISSUER,
        "oidc_client_id": CLIENT_ID,
        "oidc_client_secret": "s",
        "oidc_redirect_uri": "https://study.example.test/api/auth/callback",
        "auth_allowed_emails": OWNER_EMAIL,
    }
    return Settings(**{**base, **over})


def test_validate_auth_configuration() -> None:
    auth.validate_auth_configuration(_prod())
    auth.validate_auth_configuration(Settings(env="development"))
    for over in (
        {"oidc_issuer": ""},
        {"oidc_client_id": ""},
        {"oidc_client_secret": ""},
        {"oidc_redirect_uri": "http://study.example.test/api/auth/callback"},
        {"oidc_issuer": "http://tenant.example.test/"},
        {"public_base_url": "http://study.example.test"},
        {"auth_allowed_emails": " , "},
    ):
        with pytest.raises(RuntimeError):
            auth.validate_auth_configuration(_prod(**over))
