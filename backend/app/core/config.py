"""Central configuration for the SQL Agent backend.

All values can be overridden via environment variables (see .env.example).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "SQL Agent"
    cors_origins: str = "*"  # comma separated list, "*" allows all

    # --- Paths ---
    data_dir: str = "./data"  # holds metadata sqlite db + chroma index

    # --- Schema handling ---
    # If a database has more tables than this threshold, the agent switches
    # from full-schema injection to semantic Schema RAG.
    schema_rag_threshold: int = 15
    # Number of tables retrieved in RAG mode.
    schema_rag_top_k: int = 8
    # Age (in days) after which a cached/indexed schema is considered stale.
    schema_sync_days: int = 7
    # How often (in hours) the autonomous scheduler checks for stale schemas.
    schema_sync_interval_hours: int = 6

    # --- Few-shot example store ---
    example_top_k: int = 3

    # --- LLM defaults ---
    default_provider: str = "gemini"  # gemini | openai | anthropic
    default_model: str = "gemini-1.5-flash"

    # --- Conversation memory ---
    max_history_turns: int = 8

    # --- Query cache ---
    cache_enabled: bool = True

    # --- LLM API keys (read from env; never logged) ---
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
