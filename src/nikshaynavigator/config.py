"""All settings come from environment variables (or a local .env file)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "nikshaynavigator"
    app_version: str = "0.1.0"
    # Commit SHA used to identify the deployed application version.
    git_sha: str = "dev"

    # LLM gateway (Day 8)
    gemini_api_key: str = ""
    groq_api_key: str = ""

    llm_primary_model: str = "gemini-3.5-flash-lite"
    llm_fallback_model: str = "openai/gpt-oss-20b"

    llm_primary_base_url: str = (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    llm_fallback_base_url: str = "https://api.groq.com/openai/v1"

    llm_timeout_seconds: float = 30.0
    usd_inr: float = 95.0
    prompts_dir: Path = Path("prompts")
    # Queue and worker – Day 10
    redis_url: str = "redis://localhost:6379"
    manifest_file: Path = Path("data/manifest.jsonl")
    admin_token: str = ""
    worker_in_api: bool = False
    ingest_concurrency: int = 2
    ingest_rpm: float = 12.0
    ingest_job_timeout: int = 180
    ingest_max_tries: int = 3
    app_env: Literal["local", "ci", "production"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    data_file: Path = Path("data/sample_records.json")
    ocr_lang: str = "eng"
    # Document chunking (Day 11)
    chunk_strategy: Literal["fixed", "structure"] = "structure"
    chunk_tokens: int = 400
    chunk_overlap: int = 60
    # Embeddings - Day 12
    embed_model: str = "gemini-embedding-001"
    embed_dims: int = 768
    embed_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    embed_api_key_1: str = ""
    embed_api_key_2: str = ""
    embed_api_key_3: str = ""

    # Select the project explicitly: 1, 2, or 3.
    embed_active_key: int = Field(default=1, ge=1, le=3)
    embed_project_1_rpm: float = 30.0
    embed_project_2_rpm: float = 30.0
    embed_project_3_rpm: float = 30.0

    embed_project_1_tpm: int = 25000
    embed_project_2_tpm: int = 25000
    embed_project_3_tpm: int = 25000
    embed_batch: int = 16
    embed_tpm: int = 25000
    database_url: str


@lru_cache
def get_settings() -> Settings:
    """Build the settings once and reuse them."""
    return Settings()
