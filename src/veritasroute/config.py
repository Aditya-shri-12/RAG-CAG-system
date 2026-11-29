"""Application configuration for VeritasRoute (12-factor environment settings)."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration supporting local SQLite dev and Redis production profiles."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "VeritasRoute"
    cache_backend: Literal["sqlite", "redis"] = "sqlite"
    sqlite_path: str = "data/veritasroute.db"
    redis_url: str = "redis://localhost:6379/0"

    llm_provider: Literal["mock", "openai_compat"] = "mock"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = "llama-3.1-8b-instant"
    llm_timeout_seconds: float = 30.0

    gate_query_sim_threshold: float = 0.82
    gate_evidence_overlap_threshold: float = 0.50
    gate_support_threshold: float = 0.35

    rate_limit_rpm: int = 60
    shadow_mode_default: bool = False
    log_level: str = "INFO"


def get_settings() -> Settings:
    """Create a fresh Settings instance from environment variables."""
    return Settings()
