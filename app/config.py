"""
Application-wide configuration.

Settings are loaded from environment variables (or a `.env` file) via
pydantic-settings.  Every tunable knob lives here so the rest of the
codebase can import ``settings`` without touching ``os.environ`` directly.
"""

from __future__ import annotations

import re
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings sourced from the environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Database ─────────────────────────────────────────────────────────
    database_url: str = (
        "postgresql+asyncpg://postgres:password@localhost:5432/syndromic_surveillance"
    )

    # ── Anomaly Detection ────────────────────────────────────────────────
    anomaly_z_threshold: float = 2.5
    anomaly_lookback_days: int = 7

    # ── API ──────────────────────────────────────────────────────────────
    api_v1_prefix: str = "/api/v1"
    project_name: str = "Syndromic Surveillance System"
    debug: bool = False

    @model_validator(mode="after")
    def _normalise_database_url(self) -> "Settings":
        """Rewrite the DB URL scheme for asyncpg compatibility.

        Render (and other PaaS providers) inject ``DATABASE_URL`` with the
        ``postgres://`` or ``postgresql://`` scheme, but SQLAlchemy's async
        engine requires ``postgresql+asyncpg://``.  This validator
        transparently rewrites the scheme so no manual editing is needed.
        """
        self.database_url = re.sub(
            r"^postgres(ql)?://",
            "postgresql+asyncpg://",
            self.database_url,
        )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton of the application settings."""
    return Settings()


settings: Settings = get_settings()
