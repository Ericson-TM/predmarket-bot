from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str = Field(..., description="Anthropic API key for Claude")
    kalshi_api_key: str = Field(..., description="Kalshi read-only API key")

    claude_model: str = Field(default="claude-sonnet-4-6")
    claude_daily_usd_cap: float = Field(default=2.0, gt=0)
    claude_monthly_usd_cap: float = Field(default=50.0, gt=0)

    db_path: str = Field(default="/data/predmarket.db")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")

    polymarket_base_url: str = Field(default="https://gamma-api.polymarket.com")
    kalshi_base_url: str = Field(default="https://trading-api.kalshi.com/trade-api/v2")

    matcher_batch_size: int = Field(default=30, gt=0, le=100)
    matcher_max_parallel: int = Field(default=3, gt=0, le=10)
    matcher_confidence_threshold: float = Field(default=0.8, ge=0, le=1)
