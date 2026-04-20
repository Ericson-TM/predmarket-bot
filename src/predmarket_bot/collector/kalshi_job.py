import json
from datetime import UTC, datetime

import structlog
from sqlalchemy import Engine, text

from predmarket_bot.clients.kalshi import KalshiClient, KalshiMarket

log = structlog.get_logger()


async def run_kalshi_collector(client: KalshiClient, engine: Engine) -> None:
    started = datetime.now(UTC)
    try:
        markets = await client.fetch_open_markets()
    except Exception:
        log.error("kalshi_collector_fetch_failed", exc_info=True)
        raise

    written = 0
    errors = 0
    for m in markets:
        try:
            _upsert_market_and_snapshot(engine, m, started)
            written += 1
        except Exception:
            # Intentional broad catch: one malformed market must not kill the whole hourly run.
            # Errors are logged per-market with full context; alerting on aggregate error count
            # happens in the maintenance/heartbeat job.
            log.warning("kalshi_collector_skip", market=m.external_id, exc_info=True)
            errors += 1

    duration = (datetime.now(UTC) - started).total_seconds()
    log.info(
        "kalshi_collector_done",
        fetched=len(markets),
        written=written,
        errors=errors,
        duration_s=round(duration, 2),
    )


def _upsert_market_and_snapshot(engine: Engine, m: KalshiMarket, captured_at: datetime) -> None:
    """Insert or update the market row and append a price snapshot in a single transaction.

    Combining both writes ensures atomicity: if the snapshot insert fails, the market
    upsert is also rolled back, preventing markets from existing without any snapshot.
    """
    market_id = f"kalshi:{m.external_id}"

    # Derive midpoint prices from bid/ask orderbook; None if either side is missing.
    yes_price: float | None = None
    if m.yes_bid is not None and m.yes_ask is not None:
        yes_price = (m.yes_bid + m.yes_ask) / 2.0

    no_price: float | None = None
    if m.no_bid is not None and m.no_ask is not None:
        no_price = (m.no_bid + m.no_ask) / 2.0

    with engine.begin() as conn:
        # ON CONFLICT: first_seen_at is intentionally omitted from the UPDATE list
        # to preserve the original insert timestamp across re-observations.
        conn.execute(
            text(
                """
                INSERT INTO markets
                    (id, platform, external_id, title, subtitle, category,
                     outcomes, end_date, raw, first_seen_at, last_seen_at, is_closed)
                VALUES (:id, 'kalshi', :ext, :title, :subtitle, :category, :outcomes,
                        :end_date, :raw, :ts, :ts, FALSE)
                ON CONFLICT(platform, external_id) DO UPDATE SET
                    title = excluded.title,
                    subtitle = excluded.subtitle,
                    category = excluded.category,
                    outcomes = excluded.outcomes,
                    end_date = excluded.end_date,
                    raw = excluded.raw,
                    last_seen_at = excluded.last_seen_at
                """
            ),
            {
                "id": market_id,
                "ext": m.external_id,
                "title": m.title,
                "subtitle": m.subtitle,
                "category": m.category,
                # Phase 0: Kalshi markets are treated as binary YES/NO only.
                # Multi-outcome markets (e.g. ranked-choice) are filtered out
                # in the pre-filter (Task 10).
                "outcomes": json.dumps(["Yes", "No"]),
                "end_date": m.end_date,
                "raw": json.dumps(m.raw),
                "ts": captured_at,
            },
        )
        # NOTE: market_snapshots schema only carries yes-side raw bid/ask (yes_bid, yes_ask).
        # no_bid/no_ask from the Kalshi market model are intentionally not persisted.
        # no_price is stored as the midpoint derived from no_bid/no_ask above.
        conn.execute(
            text(
                """
                INSERT INTO market_snapshots
                    (market_id, captured_at, yes_price, no_price,
                     yes_bid, yes_ask, volume, open_interest)
                VALUES (:id, :ts, :yes, :no, :yes_bid, :yes_ask, :vol, :oi)
                """
            ),
            {
                "id": market_id,
                "ts": captured_at,
                "yes": yes_price,
                "no": no_price,
                "yes_bid": m.yes_bid,
                "yes_ask": m.yes_ask,
                "vol": m.volume,
                "oi": m.open_interest,
            },
        )
