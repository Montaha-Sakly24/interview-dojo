"""Application settings, loaded from environment variables and the .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-secret-change-me-in-production-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "Interview Dojo"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Database
    database_url: str = "postgresql+psycopg://dojo:dojo@localhost:5433/dojo"

    # Auth (JWT)
    jwt_secret_key: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # "offline": deterministic stand-ins instead of every model (end-to-end tests,
    # trying the app without Ollama). See dojo/ai/offline.py.
    ai_backend: Literal["ollama", "offline"] = "ollama"

    # LLM (local Ollama)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    # Turns text into vectors for the question bank. Changing it means re-embedding
    # every question (python -m dojo.modules.question_bank.seed --reembed).
    ollama_embedding_model: str = "nomic-embed-text"

    # Speech-to-text for voice interviews (faster-whisper, runs locally on CPU).
    whisper_model: str = "small"
    # Live captions while the candidate speaks: a faster model, re-run every second.
    whisper_live_model: str = "base"

    # Create LangGraph's checkpoint tables at startup (disabled in unit tests).
    setup_checkpointer_on_startup: bool = True

    @model_validator(mode="after")
    def _require_real_secret_in_production(self) -> "Settings":
        if self.environment == "production" and self.jwt_secret_key == DEV_JWT_SECRET:
            raise ValueError("JWT_SECRET_KEY must be set in production.")
        if self.environment == "production" and self.ai_backend == "offline":
            raise ValueError("AI_BACKEND=offline is for tests and demos, not production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read the environment only once)."""
    return Settings()
