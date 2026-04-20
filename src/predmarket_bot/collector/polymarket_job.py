import json
from datetime import UTC, datetime

import structlog
from sqlalchemy import Engine, text

from predmarket_bot.clients.polymarket import PolymarketClient, PolymarketMarket

log = structlog.get_logger()


async def run_polymarket_collector(client: PolymarketClient, engine: Engine) -> None:
    started = datetime.now(UTC)
    try:
        markets = await client.fetch_open_markets()
    except Exception:
        log.error("polymarket_collector_fetch_failed", exc_info=True)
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
            log.warning("polymarket_collector_skip", market=m.external_id, exc_info=True)
            errors += 1

    duration = (datetime.now(UTC) - started).total_seconds()
    log.info(
        "polymarket_collector_done",
        fetched=len(markets),
        written=written,
        errors=errors,
        duration_s=round(duration, 2),
    )


def _upsert_market_and_snapshot(engine: Engine, m: PolymarketMarket, captured_at: datetime) -> None:
    """Insert or update the market row and append a price snapshot in a single transaction.

    Combining both writes ensures atomicity: if the snapshot insert fails, the market
    upsert is also rolled back, preventing markets from existing without any snapshot.
    """
    market_id = f"polymarket:{m.external_id}"
    with engine.begin() as conn:
        # ON CONFLICT: first_seen_at is intentionally omitted from the UPDATE list
        # to preserve the original insert timestamp across re-observations.
        conn.execute(
            text(
                """
                INSERT INTO markets
                    (id, platform, external_id, title, subtitle, category,
                     outcomes, end_date, raw, first_seen_at, last_seen_at, is_closed)
                VALUES (:id, 'polymarket', :ext, :title, :slug, :category, :outcomes,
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
                "slug": m.slug,
                "category": m.category,
                "outcomes": json.dumps(m.outcomes),
                "end_date": m.end_date,
                "raw": json.dumps(m.raw),
                "ts": captured_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO market_snapshots
                    (market_id, captured_at, yes_price, no_price, volume, liquidity)
                VALUES (:id, :ts, :yes, :no, :vol, :liq)
                """
            ),
            {
                "id": market_id,
                "ts": captured_at,
                "yes": m.yes_price,
                "no": m.no_price,
                "vol": m.volume,
                "liq": m.liquidity,
            },
        )
