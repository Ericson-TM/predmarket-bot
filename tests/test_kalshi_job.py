from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from predmarket_bot.clients.kalshi import KalshiMarket
from predmarket_bot.collector.kalshi_job import run_kalshi_collector
from predmarket_bot.db.session import get_engine, init_db


@pytest.fixture
def db_engine(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    return engine


def _make_kalshi_market(
    external_id: str = "BTC-100K-JUL26",
    title: str = "Will BTC close above 100k Jul 2026?",
) -> KalshiMarket:
    return KalshiMarket(
        external_id=external_id,
        event_ticker="BTC-100K",
        title=title,
        subtitle="Close above $100k",
        category="crypto",
        yes_ask=0.65,
        yes_bid=0.63,
        no_ask=0.37,
        no_bid=0.35,
        volume=50000.0,
        open_interest=12000.0,
        end_date="2026-07-31T23:59:59Z",
        raw={"ticker": external_id},
    )


@pytest.mark.asyncio
async def test_collector_upserts_markets_and_appends_snapshots(db_engine):
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [_make_kalshi_market()]

    await run_kalshi_collector(mock_client, db_engine)

    # Run 2: mutate title to prove UPDATE branch fires
    mock_client.fetch_open_markets.return_value = [_make_kalshi_market(title="Updated Title")]
    await run_kalshi_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        market_count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshot_count = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()
        title_in_db = conn.execute(
            text("SELECT title FROM markets WHERE id=:id"),
            {"id": "kalshi:BTC-100K-JUL26"},
        ).scalar()

    assert market_count == 1
    assert snapshot_count == 2
    assert title_in_db == "Updated Title"


@pytest.mark.asyncio
async def test_collector_tolerates_individual_market_errors(db_engine):
    """One failing market must not kill the whole run; good markets are still written."""
    bad = _make_kalshi_market(external_id="BAD-MARKET", title="Bad Market")
    good = _make_kalshi_market(external_id="GOOD-MARKET", title="Good Market")

    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [bad, good]

    from predmarket_bot.collector import kalshi_job

    with patch.object(
        kalshi_job,
        "_upsert_market_and_snapshot",
        side_effect=[RuntimeError("boom"), None],
    ) as patched:
        # Should not raise — errors are isolated per market
        await run_kalshi_collector(mock_client, db_engine)

    assert patched.call_count == 2


@pytest.mark.asyncio
async def test_collector_raises_on_fetch_failure(db_engine):
    """A fetch-level failure must propagate — nothing is written to the DB."""
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.side_effect = RuntimeError("api down")

    with pytest.raises(RuntimeError, match="api down"):
        await run_kalshi_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
    assert count == 0


@pytest.mark.asyncio
async def test_collector_empty_markets_no_writes(db_engine):
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = []

    await run_kalshi_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        market_count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshot_count = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()

    assert market_count == 0
    assert snapshot_count == 0
