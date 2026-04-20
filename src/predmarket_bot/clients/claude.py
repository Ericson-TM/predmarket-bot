"""Claude API client for semantic market-pair matching.

Uses the Anthropic Messages API to evaluate batches of market pairs.

Includes BudgetTracker to enforce daily/monthly USD spend caps.

Known Limitation — BudgetTracker.usage_history is in-memory only.
  After a process restart the history resets to empty, which means the
  per-day and per-month totals restart at zero. A sufficiently fast restart
  loop could therefore circumvent budget caps. Persistence (e.g. SQLite or
  Redis) is deferred to Phase 1.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from anthropic import APIConnectionError, AsyncAnthropic, RateLimitError

log = structlog.get_logger()

# ---------------------------------------------------------------------------
# Retry constants
# ---------------------------------------------------------------------------

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_S = [2, 4]  # 2 delays = 3 attempts; matches Kalshi/Polymarket pattern

# ---------------------------------------------------------------------------
# Pricing table  (USD per million tokens, input/output)
# Cache-write: 1.25x input price  |  cache-read: 0.10x input price
# ---------------------------------------------------------------------------
MODEL_PRICING_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-4-7": (15.0, 75.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
}

SYSTEM_PROMPT = """You are a prediction-market analyst. Your task is to determine whether pairs of
prediction markets from Polymarket and Kalshi refer to the **same underlying event** with the
**same resolution criteria**.

For each pair, return:
- classification: "match" | "no_match" | "uncertain"
- confidence: 0.0-1.0
- similarities: array of 2-3 concrete commonalities
- differences: array of 2-3 concrete differences
- reasoning: 1-2 sentences

Scoring rubric:
- 0.9+: Same event, same resolution criteria, same timeframe (identical or near-identical)
- 0.7-0.9: Same event, minor resolution-criteria drift, same timeframe
- 0.5-0.7: Related events but different resolution criteria OR different timeframes
- <0.5: Different events or unclear

Return ONLY a valid JSON object matching this schema:
{
  "results": [
    {
      "pair_index": <int>,
      "classification": "<match|no_match|uncertain>",
      "confidence": <float>,
      "similarities": [<string>, ...],
      "differences": [<string>, ...],
      "reasoning": "<string>"
    }
  ]
}
"""


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class BudgetExceededError(Exception):
    """Raised by BudgetTracker when a call would exceed a spend cap."""


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class MatchResult:
    pair_index: int
    classification: str
    confidence: float
    similarities: list[str]
    differences: list[str]
    reasoning: str


@dataclass
class UsageRecord:
    timestamp: datetime
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    model: str
    cost_usd: float


# ---------------------------------------------------------------------------
# Budget tracker
# ---------------------------------------------------------------------------


@dataclass
class BudgetTracker:
    """Track Claude API spend and enforce daily/monthly USD caps.

    KNOWN LIMITATION: usage_history is in-memory only.
    History resets on process restart, making it possible to circumvent caps
    by restarting the process. Persistent storage is deferred to Phase 1.
    """

    daily_cap_usd: float
    monthly_cap_usd: float
    # In-memory only — see Known Limitation in class docstring
    usage_history: list[UsageRecord] = field(default_factory=list)

    @staticmethod
    def _compute_cost(
        input_tokens: int,
        output_tokens: int,
        cache_read_tokens: int,
        cache_write_tokens: int,
        model: str,
    ) -> float:
        in_price, out_price = MODEL_PRICING_USD_PER_MTOK.get(model, (3.0, 15.0))
        # Anthropic's response.usage.input_tokens already excludes cached tokens;
        # cache_creation_input_tokens and cache_read_input_tokens are additive, not subsets.
        input_cost = input_tokens * in_price / 1_000_000
        cache_write_cost = cache_write_tokens * in_price * 1.25 / 1_000_000
        cache_read_cost = cache_read_tokens * in_price * 0.10 / 1_000_000
        output_cost = output_tokens * out_price / 1_000_000
        return input_cost + cache_write_cost + cache_read_cost + output_cost

    def record_usage(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
    ) -> float:
        """Record a completed API call; return the computed cost in USD."""
        cost = self._compute_cost(
            input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, model
        )
        self.usage_history.append(
            UsageRecord(
                timestamp=datetime.now(UTC),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_read_tokens=cache_read_tokens,
                cache_write_tokens=cache_write_tokens,
                model=model,
                cost_usd=cost,
            )
        )
        return cost

    def spent_today(self) -> float:
        today = datetime.now(UTC).date()
        return sum(u.cost_usd for u in self.usage_history if u.timestamp.date() == today)

    def spent_this_month(self) -> float:
        now = datetime.now(UTC)
        return sum(
            u.cost_usd
            for u in self.usage_history
            if u.timestamp.year == now.year and u.timestamp.month == now.month
        )

    def check_or_raise(
        self,
        estimated_input: int,
        estimated_output: int,
        model: str,
    ) -> None:
        """Raise BudgetExceededError if the estimated call would exceed a cap."""
        est = self._compute_cost(estimated_input, estimated_output, 0, 0, model)
        if self.spent_today() + est > self.daily_cap_usd:
            raise BudgetExceededError(
                f"daily cap would be exceeded "
                f"(est {est:.4f}, today {self.spent_today():.4f}, cap {self.daily_cap_usd})"
            )
        if self.spent_this_month() + est > self.monthly_cap_usd:
            raise BudgetExceededError(
                f"monthly cap would be exceeded "
                f"(est {est:.4f}, month {self.spent_this_month():.4f}, cap {self.monthly_cap_usd})"
            )


# ---------------------------------------------------------------------------
# Claude matcher client
# ---------------------------------------------------------------------------


class ClaudeMatcherClient:
    """Async client that sends market pairs to Claude for semantic matching."""

    def __init__(
        self,
        api_key: str,
        model: str,
        budget: BudgetTracker,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._model = model
        self._budget = budget
        self._sleep = sleep
        # api_key is passed directly to AsyncAnthropic — never stored on self
        # to avoid accidental exposure via vars(self) or debug logs.
        self._anthropic = AsyncAnthropic(api_key=api_key)

    async def aclose(self) -> None:
        await self._anthropic.close()

    async def __aenter__(self) -> "ClaudeMatcherClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def evaluate_pairs(
        self,
        pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
    ) -> list[MatchResult]:
        """Evaluate a batch of (pm_title, ks_title, pm_meta, ks_meta) pairs.

        Returns an empty list immediately when pairs is empty (no API call).
        """
        if not pairs:
            return []

        user_content = self._build_user_content(pairs)
        est_input = len(SYSTEM_PROMPT) // 4 + len(user_content) // 4
        est_output = len(pairs) * 150
        self._budget.check_or_raise(est_input, est_output, self._model)

        # Prompt caching intentionally disabled in Phase 0 — the current SYSTEM_PROMPT
        # is below Sonnet's 1024-token cache minimum, so cache_control would be a no-op.
        # Re-enable in Task 11 when the matcher prompt module grows to include full rubric.
        response = None
        for attempt in range(RETRY_ATTEMPTS):
            try:
                response = await self._anthropic.messages.create(
                    model=self._model,
                    max_tokens=min(8000, len(pairs) * 300),
                    system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_content}],
                )
                break
            except (RateLimitError, APIConnectionError):
                is_last = attempt == RETRY_ATTEMPTS - 1
                if is_last:
                    raise
                await self._sleep(RETRY_BACKOFF_S[attempt])

        assert response is not None  # loop always breaks or raises

        cost = self._budget.record_usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cache_read_tokens=getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
            model=self._model,
        )
        log.info(
            "claude_matcher_call",
            pairs=len(pairs),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=round(cost, 5),
        )

        text = next((b.text for b in response.content if b.type == "text"), "")
        return self._parse_response(text)

    @staticmethod
    def _build_user_content(
        pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
    ) -> str:
        lines = [f"Evaluate these {len(pairs)} market pairs:\n"]
        for i, (pm_title, ks_title, pm_meta, ks_meta) in enumerate(pairs):
            lines.append(f"--- Pair {i} ---")
            lines.append(f"Polymarket: {pm_title}")
            lines.append(
                f"  category={pm_meta.get('category')}, end_date={pm_meta.get('end_date')}"
            )
            lines.append(f"Kalshi: {ks_title}")
            lines.append(
                f"  category={ks_meta.get('category')}, end_date={ks_meta.get('end_date')}"
            )
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _parse_response(text: str) -> list[MatchResult]:
        """Parse Claude's JSON response, handling optional ```json ... ``` fences."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(line for line in lines if not line.startswith("```"))
        data: dict[str, Any] = json.loads(text)
        return [
            MatchResult(
                pair_index=r.get("pair_index", i),
                classification=r["classification"],
                confidence=float(r["confidence"]),
                similarities=r.get("similarities", []),
                differences=r.get("differences", []),
                reasoning=r.get("reasoning", ""),
            )
            for i, r in enumerate(data.get("results", []))
        ]
