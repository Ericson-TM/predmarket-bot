# predmarket-bot — Phase 0

Prediction Market Arbitrage Opportunity Research Bot.

Tracks Polymarket + Kalshi markets hourly, uses Claude once daily to identify
semantically equivalent market pairs, and records price-spread opportunities.

**Status:** Phase 0 (research, no trading).

## Docs

- Spec: `../docs/superpowers/specs/2026-04-19-predmarket-bot-phase0-design.md`
- Plan: `../docs/superpowers/plans/2026-04-19-predmarket-bot-phase0.md`
- Deployment: `DEPLOYMENT.md`

## Quick Start (Local Dev)

```bash
# Install uv: https://github.com/astral-sh/uv
uv sync --all-extras

# Config
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY and KALSHI_API_KEY

mkdir -p ./data
export DB_PATH=./data/predmarket.db

# Run tests
uv run pytest -v

# Run bot locally
uv run python -m predmarket_bot.main
```

## Architecture

Single Python container, three internal modules:
- `collector/` — hourly fetch of Polymarket + Kalshi markets
- `matcher/` — daily Claude-based semantic matching (Sonnet 4.6)
- `analyzer/` — post-hoc analysis notebook

SQLite persistent volume, APScheduler in-process, httpx async, pydantic-settings config.

## Run Analysis

After 2-3 weeks of data collection:
```bash
uv run --extra analysis python notebooks/opportunity_report.py
```

## Exit Criteria (Phase 0 → Phase 1)

Proceed to Phase 1 (paper trading) if:
- ≥ 10 opportunities recorded
- ≥ 5 profitable after fees
- ≥ 1 with peak spread > 3% and duration > 6h

See spec for full criteria.
