from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.claude import MatchResult
from predmarket_bot.clients.kalshi import KalshiMarket
from predmarket_bot.clients.polymarket import PolymarketMarket
from predmarket_bot.collector.kalshi_job import run_kalshi_collector
from predmarket_bot.collector.polymarket_job import run_polymarket_collector
from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.jobs.maintenance import mark_closed_markets
from predmarket_bot.matcher.job import run_matcher


@pytest.mark.asyncio
async def test_full_pipeline_with_mocked_clients(tmp_path: Path):
    engine = get_engine(str(tmp_path / "e2e.db"))
    init_db(engine)

    pm_mock = AsyncMock()
    pm_mock.fetch_open_markets.return_value = [
        PolymarketMarket(
            external_id="pm_btc",
            title="Will Bitcoin hit 100k by June 2026?",
            slug="btc-100k",
            category="crypto",
            outcomes=["Yes", "No"],
            yes_price=0.62,
            no_price=0.38,
            volume=10000,
            liquidity=5000,
            end_date="2026-06-30T23:59:59Z",
            raw={"id": "pm_btc"},
        )
    ]

    ks_mock = AsyncMock()
    ks_mock.fetch_open_markets.return_value = [
        KalshiMarket(
            external_id="ks_btc",
            event_ticker="BTCPRICE",
            title="Bitcoin above 100k Jul 2026",
            subtitle=None,
            category="CRYPTO",
            yes_ask=0.65,
            yes_bid=0.63,
            no_ask=0.37,
            no_bid=0.35,
            volume=15000,
            open_interest=8000,
            end_date="2026-07-10T23:59:59Z",  # 10 days after PM end_date; within DATE_WINDOW
            raw={"ticker": "ks_btc"},
        )
    ]

    await run_polymarket_collector(pm_mock, engine)
    await run_kalshi_collector(ks_mock, engine)
    mark_closed_markets(engine)

    claude_mock = AsyncMock()
    claude_mock.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=0,
            classification="match",
            confidence=0.92,
            similarities=["Both ask about Bitcoin 100k in mid-2026"],
            differences=["Different exact end dates"],
            reasoning="Same event, same timeframe",
        )
    ]
    await run_matcher(engine, claude_mock, 30, 0.8, "claude-sonnet-4-6")

    with engine.connect() as conn:
        opportunities = conn.execute(text("SELECT COUNT(*) FROM opportunities")).scalar()
        candidates = conn.execute(text("SELECT COUNT(*) FROM match_candidates")).scalar()
        markets = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshots = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()

    assert markets == 2
    assert snapshots == 2
    assert candidates == 1
    assert opportunities == 1
