from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    max_context_tokens_per_call: int = 2048
    max_research_steps: int = 12
    max_tool_results_in_memory: int = 8
    max_url_fetch_bytes: int = 120_000
    max_search_hits_per_query: int = 5

    memory_db_path: str = "data/memory.sqlite3"

    # Session cost accounting (USD): added in agent via add_cost; tune to match your priced APIs.
    estimated_search_cost_usd: float = 0.001
    estimated_fetch_cost_usd: float = 0.002


settings = Settings()

