from datetime import UTC, datetime

import structlog
from sqlalchemy import Engine, text

log = structlog.get_logger()


def mark_closed_markets(engine: Engine, now: datetime | None = None) -> int:
    if now is None:
        now = datetime.now(UTC)
    with engine.begin() as conn:
        result = conn.execute(
            text(
                """UPDATE markets SET is_closed = 1
                WHERE is_closed = 0 AND end_date IS NOT NULL AND end_date < :now"""
            ),
            {"now": now},
        )
    log.info("mark_closed_done", updated=result.rowcount)
    return result.rowcount


def heartbeat() -> None:
    log.info("heartbeat", ts=datetime.now(UTC).isoformat())


def check_integrity(engine: Engine) -> bool:
    with engine.connect() as conn:
        rows = conn.execute(text("PRAGMA integrity_check")).fetchall()
    ok = len(rows) == 1 and rows[0][0] == "ok"
    if ok:
        log.info("integrity_check_ok")
    else:
        log.error("integrity_check_failed", rows=[r[0] for r in rows])
    return ok
