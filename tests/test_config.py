import pytest
from pydantic import ValidationError

from predmarket_bot.config import Settings


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("KALSHI_API_KEY", "kalshi-test")
    monkeypatch.setenv("DB_PATH", "/tmp/test.db")

    s = Settings()

    assert s.anthropic_api_key == "sk-ant-test"
    assert s.kalshi_api_key == "kalshi-test"
    assert s.db_path == "/tmp/test.db"
    assert s.claude_daily_usd_cap == 2.0
    assert s.claude_monthly_usd_cap == 50.0
    assert s.log_level == "INFO"
    assert s.claude_model == "claude-sonnet-4-6"


def test_settings_missing_required_raises(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("KALSHI_API_KEY", raising=False)

    with pytest.raises(ValidationError):
        Settings()
