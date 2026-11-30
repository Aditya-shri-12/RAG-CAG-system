"""Application configuration for VeritasRoute (12-factor environment settings)."""

from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration supporting local SQLite dev and Redis/Qdrant production profiles."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "VeritasRoute"
    cache_backend: Literal["sqlite", "redis"] = "sqlite"
    sqlite_path: str = "data/veritasroute.db"
    redis_url: str = "redis://localhost:6379/0"

    retriever_backend: Literal["local", "qdrant"] = "local"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "veritasroute_docs"

    llm_provider: Literal["mock", "openai_compat", "gemini"] = "mock"
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    gemini_api_key: str = ""
    llm_model: str = "gemini-flash-lite-latest"
    llm_timeout_seconds: float = 30.0

    gate_query_sim_threshold: float = 0.82
    gate_evidence_overlap_threshold: float = 0.50
    gate_support_threshold: float = 0.35

    @field_validator("gate_query_sim_threshold", "gate_evidence_overlap_threshold", "gate_support_threshold")
    @classmethod
    def _validate_gate_threshold(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"Gate threshold must be between 0.0 and 1.0, got {v}")
        return v

    rate_limit_rpm: int = 60
    shadow_mode_default: bool = False
    log_level: str = "INFO"


def get_settings() -> Settings:
    """Create a fresh Settings instance from environment variables."""
    return Settings()
