from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.claude import BudgetExceededError, MatchResult
from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.matcher.job import run_matcher


@pytest.fixture
def seeded_db(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO markets"
                " (id, platform, external_id, title, category, outcomes, end_date, raw, is_closed)"
                " VALUES"
                " ('polymarket:PM1', 'polymarket', 'PM1', 'Will BTC hit 100k?',"
                "  'crypto', '[\"Yes\",\"No\"]', '2026-07-08T23:59:59Z', '{}', 0),"
                " ('kalshi:KS1', 'kalshi', 'KS1', 'BTC closes above 100k Jul 2026',"
                "  'CRYPTO', '[\"Yes\",\"No\"]', '2026-07-15T23:59:59Z', '{}', 0),"
                " ('kalshi:KS2', 'kalshi', 'KS2', 'Unrelated sports market',"
                "  'SPORTS', '[\"Yes\",\"No\"]', '2026-07-10T23:59:59Z', '{}', 0)"
            )
        )
    return engine


@pytest.mark.asyncio
async def test_matcher_creates_candidates_and_opportunities(seeded_db):
    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=0,
            classification="match",
            confidence=0.92,
            similarities=["s1", "s2"],
            differences=["d1"],
            reasoning="match reason",
        )
    ]

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=30,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    with seeded_db.connect() as conn:
        candidates = conn.execute(
            text(
                "SELECT polymarket_id, kalshi_id, classification, confidence"
                " FROM match_candidates"
            )
        ).fetchall()
        opportunities = conn.execute(
            text("SELECT candidate_id FROM opportunities")
        ).fetchall()

    assert len(candidates) == 1
    assert candidates[0].polymarket_id == "polymarket:PM1"
    assert candidates[0].kalshi_id == "kalshi:KS1"
    assert candidates[0].classification == "match"
    assert candidates[0].confidence == 0.92
    assert len(opportunities) == 1


@pytest.mark.asyncio
async def test_matcher_skips_already_classified(seeded_db):
    with seeded_db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO match_candidates"
                " (polymarket_id, kalshi_id, classification, confidence, model)"
                " VALUES ('polymarket:PM1', 'kalshi:KS1', 'no_match', 0.85, 'claude-sonnet-4-6')"
            )
        )

    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.return_value = []

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=30,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    fake_claude.evaluate_pairs.assert_not_called()

    with seeded_db.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM match_candidates")).scalar()
    assert count == 1


_TRUMP_MARKETS_SQL = (
    "INSERT INTO markets"
    " (id, platform, external_id, title, category, outcomes, end_date, raw, is_closed)"
    " VALUES"
    " ('polymarket:PM2', 'polymarket', 'PM2', 'Trump 2028?',"
    "  'politics', '[\"Yes\",\"No\"]', '2028-11-05T23:59:59Z', '{}', 0),"
    " ('kalshi:KS3', 'kalshi', 'KS3', 'Trump wins presidency 2028',"
    "  'POL', '[\"Yes\",\"No\"]', '2028-11-06T23:59:59Z', '{}', 0)"
)


@pytest.mark.asyncio
async def test_matcher_handles_batch_error_and_continues(seeded_db):
    with seeded_db.begin() as conn:
        conn.execute(text(_TRUMP_MARKETS_SQL))

    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.side_effect = [
        Exception("claude api error"),
        [
            MatchResult(
                pair_index=0,
                classification="match",
                confidence=0.9,
                similarities=["a"],
                differences=["b"],
                reasoning="r",
            )
        ],
    ]

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=1,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    with seeded_db.connect() as conn:
        rows = conn.execute(
            text("SELECT polymarket_id, kalshi_id FROM match_candidates")
        ).fetchall()
    assert len(rows) == 1
    # Exactly one of the two candidate pairs must have survived — not both.
    expected_pairs = {
        ("polymarket:PM1", "kalshi:KS1"),
        ("polymarket:PM2", "kalshi:KS3"),
    }
    assert (rows[0].polymarket_id, rows[0].kalshi_id) in expected_pairs


@pytest.mark.asyncio
async def test_matcher_low_confidence_match_no_opportunity(seeded_db):
    """classification=match but confidence below threshold → candidate row, no opportunity."""
    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=0,
            classification="match",
            confidence=0.7,
            similarities=["s1"],
            differences=["d1"],
            reasoning="weak match",
        )
    ]

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=30,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    with seeded_db.connect() as conn:
        candidate_count = conn.execute(
            text("SELECT COUNT(*) FROM match_candidates")
        ).scalar()
        opportunity_count = conn.execute(
            text("SELECT COUNT(*) FROM opportunities")
        ).scalar()

    assert candidate_count == 1
    assert opportunity_count == 0


@pytest.mark.asyncio
async def test_matcher_uncertain_classification_no_opportunity(seeded_db):
    """classification=uncertain, confidence=0.95 → candidate row, no opportunity.
    Only classification=match triggers opportunity creation."""
    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=0,
            classification="uncertain",
            confidence=0.95,
            similarities=["s1"],
            differences=["d1"],
            reasoning="uncertain but similar",
        )
    ]

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=30,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    with seeded_db.connect() as conn:
        candidate_count = conn.execute(
            text("SELECT COUNT(*) FROM match_candidates")
        ).scalar()
        opportunity_count = conn.execute(
            text("SELECT COUNT(*) FROM opportunities")
        ).scalar()

    assert candidate_count == 1
    assert opportunity_count == 0


@pytest.mark.asyncio
async def test_matcher_budget_exceeded_stops_processing(seeded_db):
    """BudgetExceededError on the first batch → second batch never called."""
    with seeded_db.begin() as conn:
        conn.execute(text(_TRUMP_MARKETS_SQL))

    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.side_effect = BudgetExceededError("daily cap exceeded")

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=1,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    # Budget error stops the loop immediately — only one batch attempted
    assert fake_claude.evaluate_pairs.call_count == 1

    # No partial DB state should have been persisted before the budget stop
    with seeded_db.connect() as conn:
        candidate_count = conn.execute(
            text("SELECT COUNT(*) FROM match_candidates")
        ).scalar()
        opportunity_count = conn.execute(
            text("SELECT COUNT(*) FROM opportunities")
        ).scalar()
    assert candidate_count == 0
    assert opportunity_count == 0


@pytest.mark.asyncio
async def test_matcher_invalid_pair_index_is_skipped(seeded_db):
    """Claude returns pair_index=99 (out of range) → skipped; valid pair_index=0 → saved."""
    fake_claude = AsyncMock()
    fake_claude.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=99,
            classification="match",
            confidence=0.95,
            similarities=["s1"],
            differences=["d1"],
            reasoning="invalid index",
        ),
        MatchResult(
            pair_index=0,
            classification="match",
            confidence=0.91,
            similarities=["s2"],
            differences=["d2"],
            reasoning="valid index",
        ),
    ]

    await run_matcher(
        engine=seeded_db,
        claude=fake_claude,
        batch_size=30,
        confidence_threshold=0.8,
        model="claude-sonnet-4-6",
    )

    with seeded_db.connect() as conn:
        candidate_count = conn.execute(
            text("SELECT COUNT(*) FROM match_candidates")
        ).scalar()
        opportunity_count = conn.execute(
            text("SELECT COUNT(*) FROM opportunities")
        ).scalar()

    # Only the valid pair_index=0 result is persisted
    assert candidate_count == 1
    assert opportunity_count == 1
