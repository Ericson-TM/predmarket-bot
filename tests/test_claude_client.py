import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from predmarket_bot.clients.claude import (
    BudgetExceededError,
    BudgetTracker,
    ClaudeMatcherClient,
    MatchResult,
)

# ---------------------------------------------------------------------------
# BudgetTracker unit tests (sync — no @pytest.mark.asyncio needed)
# ---------------------------------------------------------------------------


def test_budget_tracker_allows_under_cap():
    t = BudgetTracker(daily_cap_usd=2.0, monthly_cap_usd=50.0)
    t.record_usage(1000, 500, model="claude-sonnet-4-6")
    # Sonnet: 1000 * $3/MTok + 500 * $15/MTok = $0.003 + $0.0075 = $0.0105
    assert t.spent_today() == pytest.approx(0.0105)


def test_budget_tracker_blocks_over_daily_cap():
    t = BudgetTracker(daily_cap_usd=0.01, monthly_cap_usd=50.0)
    with pytest.raises(BudgetExceededError, match="daily"):
        t.check_or_raise(
            estimated_input=100_000, estimated_output=100_000, model="claude-sonnet-4-6"
        )


def test_budget_tracker_monthly_cap():
    t = BudgetTracker(daily_cap_usd=50.0, monthly_cap_usd=0.01)
    with pytest.raises(BudgetExceededError, match="monthly"):
        t.check_or_raise(
            estimated_input=100_000, estimated_output=100_000, model="claude-sonnet-4-6"
        )


def test_compute_cost_with_cache_tokens():
    # Anthropic billing: response.usage.input_tokens EXCLUDES cache tokens.
    # cache_creation_input_tokens and cache_read_input_tokens are additive.
    # Formula: input_tokens * rate + cache_write_tokens * rate * 1.25
    #          + cache_read_tokens * rate * 0.10
    cost = BudgetTracker._compute_cost(
        input_tokens=100,
        output_tokens=0,
        cache_read_tokens=500,
        cache_write_tokens=200,
        model="claude-sonnet-4-6",
    )
    # (100 * 3.0 + 500 * 3.0 * 0.10 + 200 * 3.0 * 1.25) / 1_000_000
    # = (300 + 150 + 750) / 1_000_000
    # = 1200 / 1_000_000 = 0.0012
    assert cost == pytest.approx(0.0012)


# ---------------------------------------------------------------------------
# ClaudeMatcherClient async tests — ALL require @pytest.mark.asyncio
# (asyncio_mode = "strict" in pyproject.toml — unmarked async tests would fail)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evaluate_pairs_returns_parsed_results(monkeypatch):
    fake_response = MagicMock()
    fake_response.content = [
        MagicMock(
            type="text",
            text=(
                '{"results":[{"pair_index":0,"classification":"match",'
                '"confidence":0.9,"similarities":["a"],"differences":["b"],"reasoning":"r"}]}'
            ),
        )
    ]
    fake_response.usage = MagicMock(
        input_tokens=1000,
        output_tokens=500,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
    )

    fake_anthropic = MagicMock()
    fake_anthropic.messages.create = AsyncMock(return_value=fake_response)

    client = ClaudeMatcherClient(
        api_key="test",
        model="claude-sonnet-4-6",
        budget=BudgetTracker(daily_cap_usd=10, monthly_cap_usd=100),
    )
    # Inject mock — client._anthropic is the only reference to the SDK object
    client._anthropic = fake_anthropic

    pairs = [("PM Title A", "Kalshi Title B", {"pm_meta": 1}, {"ks_meta": 2})]
    results = await client.evaluate_pairs(pairs)

    assert len(results) == 1
    assert isinstance(results[0], MatchResult)
    assert results[0].classification == "match"
    assert results[0].confidence == 0.9


@pytest.mark.asyncio
async def test_evaluate_pairs_empty_returns_empty_list():
    """The `if not pairs: return []` guard must short-circuit before any API call."""
    client = ClaudeMatcherClient(
        api_key="test",
        model="claude-sonnet-4-6",
        budget=BudgetTracker(daily_cap_usd=10, monthly_cap_usd=100),
    )
    results = await client.evaluate_pairs([])
    assert results == []


# ---------------------------------------------------------------------------
# _parse_response static-method tests (sync, testing code-fence stripping)
# ---------------------------------------------------------------------------


def test_parse_response_handles_code_fence():
    """Claude sometimes wraps JSON in ```json ... ``` fences — parser must strip them."""
    inner = json.dumps(
        {
            "results": [
                {
                    "pair_index": 0,
                    "classification": "uncertain",
                    "confidence": 0.55,
                    "similarities": ["same topic"],
                    "differences": ["different scope"],
                    "reasoning": "Hard to tell",
                }
            ]
        }
    )
    fenced = f"```json\n{inner}\n```"
    results = ClaudeMatcherClient._parse_response(fenced)
    assert len(results) == 1
    assert results[0].classification == "uncertain"
    assert results[0].confidence == 0.55


def test_parse_response_uses_fixture(fixtures_dir: Path):
    """Round-trip: parse the canonical fixture and verify both entries."""
    raw = (fixtures_dir / "claude_match_response.json").read_text()
    results = ClaudeMatcherClient._parse_response(raw)
    assert len(results) == 2
    assert results[0].classification == "match"
    assert results[0].confidence == 0.92
    assert results[1].classification == "no_match"
    assert results[1].pair_index == 1


def test_parse_response_missing_results_key():
    """_parse_response must return empty list when 'results' key is absent."""
    results = ClaudeMatcherClient._parse_response('{"other_field": 1}')
    assert results == []
