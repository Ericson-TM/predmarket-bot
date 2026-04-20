from pathlib import Path

import pytest
from sqlalchemy import text

from predmarket_bot.db.session import get_engine, init_db


def test_init_db_creates_all_tables(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ).fetchall()
    tables = {r[0] for r in rows}

    assert "markets" in tables
    assert "market_snapshots" in tables
    assert "match_candidates" in tables
    assert "opportunities" in tables


def test_init_db_is_idempotent(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    init_db(engine)  # Should not raise


def test_wal_mode_enabled(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.connect() as conn:
        mode = conn.execute(text("PRAGMA journal_mode")).scalar()
    assert mode == "wal"


def test_foreign_keys_enforced(tmp_path: Path):
    """Verify that PRAGMA foreign_keys=ON is active — an orphan insert must fail."""
    from sqlalchemy.exc import IntegrityError

    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.begin() as conn, pytest.raises(IntegrityError):
        conn.execute(
            text(
                "INSERT INTO market_snapshots (market_id, captured_at) "
                "VALUES ('nonexistent', CURRENT_TIMESTAMP)"
            )
        )
