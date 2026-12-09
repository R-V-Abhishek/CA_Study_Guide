"""Runtime settings, read from the environment and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CASTUDY_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://castudy:castudy@127.0.0.1:55432/castudy"
    blob_root: Path = Path("data/blobs")
    inbox_root: Path = Path("data/inbox")
    cache_root: Path = Path("data/cache")  # OCR cache, page renders, OCR vocabulary

    # B4 API and auth. `production` refuses the dev sign-in and insecure cookies.
    env: Literal["development", "test", "production"] = "development"
    public_base_url: str = "http://localhost:8000"
    allowed_origins: str = ""  # extra comma-separated origins (dev/test only), e.g. Vite
    oidc_issuer: str = ""  # e.g. https://<tenant>.auth0.com/
    oidc_client_id: str = ""
    oidc_client_secret: SecretStr = SecretStr("")
    oidc_redirect_uri: str = ""  # <public_base_url>/api/auth/callback
    auth_allowed_emails: str = ""  # comma-separated verified emails that may sign in

    # F0: the built web app, served at `/` when `<web_dist>/index.html` exists.
    web_dist: Path = Path("web/dist")


@lru_cache
def get_settings() -> Settings:
    return Settings()
