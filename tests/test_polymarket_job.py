from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text

from predmarket_bot.clients.polymarket import PolymarketMarket
from predmarket_bot.collector.polymarket_job import run_polymarket_collector
from predmarket_bot.db.session import get_engine, init_db


@pytest.fixture
def db_engine(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    return engine


def _make_market(external_id: str = "0xabc", title: str = "Will BTC hit 100k?") -> PolymarketMarket:
    return PolymarketMarket(
        external_id=external_id,
        title=title,
        slug="btc-100k",
        category="crypto",
        outcomes=["Yes", "No"],
        yes_price=0.62,
        no_price=0.38,
        volume=12345.0,
        liquidity=5000.0,
        end_date="2026-06-30T23:59:59Z",
        raw={"id": external_id},
    )


@pytest.mark.asyncio
async def test_collector_upserts_markets_and_appends_snapshots(db_engine):
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [_make_market()]

    await run_polymarket_collector(mock_client, db_engine)

    # Run 2: mutate title to prove UPDATE branch fires
    mock_client.fetch_open_markets.return_value = [_make_market(title="Updated Title")]
    await run_polymarket_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        markets = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshots = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()
        title_in_db = conn.execute(
            text("SELECT title FROM markets WHERE id=:id"),
            {"id": "polymarket:0xabc"},
        ).scalar()

    assert markets == 1
    assert snapshots == 2
    assert title_in_db == "Updated Title"


@pytest.mark.asyncio
async def test_collector_tolerates_individual_market_errors(db_engine):
    """One failing market must not kill the whole run; good markets are still written."""
    good = _make_market(external_id="ok", title="Good Market")
    bad = _make_market(external_id="bad", title="Bad Market")

    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [bad, good]

    # Patch _upsert_market_and_snapshot so the first call (bad market) raises,
    # the second call (good market) succeeds normally.
    from predmarket_bot.collector import polymarket_job

    original = polymarket_job._upsert_market_and_snapshot
    _inner_call_count = 0

    def _side_effect(engine, m, captured_at):
        nonlocal _inner_call_count
        _inner_call_count += 1
        if _inner_call_count == 1:
            raise RuntimeError("simulated DB error for bad market")
        return original(engine, m, captured_at)

    patched = MagicMock(side_effect=_side_effect)

    with patch.object(polymarket_job, "_upsert_market_and_snapshot", patched):
        # Should not raise — errors are isolated per market
        await run_polymarket_collector(mock_client, db_engine)

    # If the patch target is ever renamed, call_count stays 0 and this fails explicitly.
    assert patched.call_count == 2

    with db_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshots = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()

    # Only the good market (second call) should have been written
    assert count == 1
    assert snapshots == 1


@pytest.mark.asyncio
async def test_collector_raises_on_fetch_failure(db_engine):
    """A fetch-level failure must propagate — nothing is written to the DB."""
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.side_effect = RuntimeError("api down")

    with pytest.raises(RuntimeError, match="api down"):
        await run_polymarket_collector(mock_client, db_engine)

    # DB should be empty — nothing written before failure
    with db_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
    assert count == 0


@pytest.mark.asyncio
async def test_collector_empty_markets_no_writes(db_engine):
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = []

    await run_polymarket_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
    assert count == 0
