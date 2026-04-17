"""Application settings loaded from environment variables and .env file."""

from __future__ import annotations

import functools
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file.

    Attributes:
        anthropic_api_key: API key for Anthropic Claude.
        gmail_credentials_path: Path to Gmail OAuth2 credentials JSON.
        gmail_token_path: Path to store the Gmail OAuth token.
        database_url: SQLAlchemy database connection URL.
        google_sheet_id: Optional Google Sheets ID for sync.
        email_check_interval: Minutes between email checks.
        advisor_model: Claude model identifier for the advisor module.
        log_level: Logging level.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    anthropic_api_key: str = ""
    gmail_credentials_path: Path = Path("~/.jobpilot/credentials.json")
    gmail_token_path: Path = Path("~/.jobpilot/token.json")
    database_url: str = "sqlite:///~/.jobpilot/jobpilot.db"
    google_sheet_id: str | None = None
    email_check_interval: int = 60
    classifier_model: str = "claude-haiku-4-5-20251001"
    advisor_model: str = "claude-sonnet-4-20250514"
    log_level: str = "INFO"


@functools.lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance.

    Returns:
        The application Settings loaded from environment.
    """
    return Settings()
