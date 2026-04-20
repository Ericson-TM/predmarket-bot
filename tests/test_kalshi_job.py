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
    yes_bid: float | None = 0.63,
    yes_ask: float | None = 0.65,
    no_bid: float | None = 0.35,
    no_ask: float | None = 0.37,
    volume: float | None = 50000.0,
    open_interest: float | None = 12000.0,
) -> KalshiMarket:
    return KalshiMarket(
        external_id=external_id,
        event_ticker="BTC-100K",
        title=title,
        subtitle="Close above $100k",
        category="crypto",
        yes_ask=yes_ask,
        yes_bid=yes_bid,
        no_ask=no_ask,
        no_bid=no_bid,
        volume=volume,
        open_interest=open_interest,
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

    with db_engine.connect() as conn:
        snap_row = conn.execute(
            text("""
                SELECT yes_bid, yes_ask, yes_price, no_price, open_interest, volume
                FROM market_snapshots
                ORDER BY captured_at ASC
                LIMIT 1
            """)
        ).fetchone()

    # Verify yes_bid/yes_ask mapping, midpoint calculation, and open_interest value
    assert snap_row.yes_bid == 0.63
    assert snap_row.yes_ask == 0.65
    assert snap_row.yes_price == pytest.approx(0.64)  # midpoint of 0.63 and 0.65
    assert snap_row.no_price == pytest.approx(0.36)   # midpoint of no_bid=0.35 and no_ask=0.37
    assert snap_row.open_interest == 12000.0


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


@pytest.mark.asyncio
async def test_collector_none_bid_ask_yields_null_midpoint(db_engine):
    market = _make_kalshi_market(yes_bid=None, yes_ask=None, no_bid=None, no_ask=None)
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [market]

    await run_kalshi_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        snap = conn.execute(
            text("SELECT yes_price, no_price, yes_bid, yes_ask FROM market_snapshots")
        ).fetchone()

    assert snap.yes_price is None
    assert snap.no_price is None
    assert snap.yes_bid is None
    assert snap.yes_ask is None
