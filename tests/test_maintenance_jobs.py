from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from structlog.testing import capture_logs

from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.jobs.maintenance import (
    check_integrity,
    heartbeat,
    mark_closed_markets,
)


@pytest.fixture
def db_engine(tmp_path: Path):
    engine = get_engine(str(tmp_path / "t.db"))
    init_db(engine)
    return engine


def test_mark_closed_flags_past_end_date(db_engine):
    past = datetime.now(UTC) - timedelta(days=1)
    future = datetime.now(UTC) + timedelta(days=5)
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO markets"
                " (id, platform, external_id, title, outcomes, end_date, raw, is_closed)"
                " VALUES"
                " ('polymarket:A', 'polymarket', 'A', 'old', '[]', :past, '{}', 0),"
                " ('polymarket:B', 'polymarket', 'B', 'new', '[]', :future, '{}', 0)"
            ),
            {"past": past, "future": future},
        )

    updated = mark_closed_markets(db_engine)
    assert updated == 1

    with db_engine.connect() as conn:
        closed = conn.execute(
            text("SELECT is_closed FROM markets WHERE id=:id"), {"id": "polymarket:A"}
        ).scalar()
        open_ = conn.execute(
            text("SELECT is_closed FROM markets WHERE id=:id"), {"id": "polymarket:B"}
        ).scalar()
    assert closed == 1
    assert open_ == 0


def test_heartbeat_logs_alive():
    with capture_logs() as logs:
        heartbeat()
    assert any(e["event"] == "heartbeat" for e in logs)
    assert any("ts" in e for e in logs)


def test_check_integrity_ok(db_engine):
    result = check_integrity(db_engine)
    assert result is True
