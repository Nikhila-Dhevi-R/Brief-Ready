"""
Application configuration using Pydantic BaseSettings.

Reads environment variables from `backend/.env` (if present) and the system
environment. Keeps secrets such as GEMINI_API_KEY strictly on the backend.
"""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


# Resolve path to backend/.env regardless of where uvicorn is launched from
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed configuration settings for the BriefReady API."""

    app_name: str = "BriefReady API"
    app_version: str = "0.1.0"
    app_env: str = "development"

    # Gemini API configuration (used starting in Phase 2)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 45.0

    # OpenAI API configuration
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: float = 45.0

    # Optional default canonical model ID (falls back to first configured provider model)
    default_ai_model: str = ""

    # Comma-separated list of allowed frontend origins
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # MVP limits (referenced by validation and frontend display)
    max_request_chars: int = 5000
    max_clarification_rounds: int = 3
    daily_analysis_limit: int = 5

    # Production database and authentication cookie settings
    database_url: str = ""
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        """Return CORS origins as a cleaned list of strings."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def is_gemini_configured(self) -> bool:
        """Check whether a non-placeholder Gemini API key is set."""
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your_gemini_api_key_here"

    @property
    def is_openai_configured(self) -> bool:
        """Check whether a non-placeholder OpenAI API key is set."""
        key = self.openai_api_key.strip()
        return bool(key) and key != "your_openai_api_key_here"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is read once."""
    return Settings()

