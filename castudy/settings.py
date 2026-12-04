"""Runtime settings, read from the environment and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CASTUDY_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://castudy:castudy@127.0.0.1:55432/castudy"
    blob_root: Path = Path("data/blobs")
    inbox_root: Path = Path("data/inbox")
    cache_root: Path = Path("data/cache")  # OCR cache, page renders, OCR vocabulary


@lru_cache
def get_settings() -> Settings:
    return Settings()
