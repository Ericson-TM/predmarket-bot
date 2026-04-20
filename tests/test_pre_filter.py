from datetime import UTC, datetime, timedelta

from predmarket_bot.matcher.pre_filter import (
    MarketRef,
    extract_keywords,
    find_candidate_pairs,
    map_category,
)


def test_extract_keywords_removes_stopwords_lowercase():
    result = extract_keywords("Will Bitcoin reach $100k by 2026?")
    assert "bitcoin" in result
    assert "100k" in result
    assert "2026" in result
    assert "will" not in result
    assert "by" not in result


def test_extract_keywords_handles_punctuation():
    result = extract_keywords("Trump wins 2028 election?!")
    assert "trump" in result
    assert "2028" in result
    assert "election" in result


def test_extract_keywords_min_length_filters_single_chars():
    result = extract_keywords("BTC 1 I dollar")
    assert "1" not in result
    assert "i" not in result  # single letter also filtered
    assert "btc" in result
    assert "dollar" in result


def test_map_category_kalshi_to_shared():
    assert map_category("POL", "kalshi") == "politics"
    assert map_category("CRYPTO", "kalshi") == "crypto"
    assert map_category("politics", "polymarket") == "politics"


def test_map_category_unknown():
    assert map_category("UNKNOWN_X", "kalshi") is None
    assert map_category("politics", "polymarket") == "politics"


def test_find_candidate_pairs_matches_category_keyword_date():
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Will Bitcoin hit 100k by June 2026?",
            category="crypto",
            end_date=datetime(2026, 6, 30, tzinfo=UTC),
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Bitcoin closes above 100k Jul 2026",
            category="CRYPTO",
            end_date=datetime(2026, 7, 10, tzinfo=UTC),  # 10 days later — within 14-day window
        ),
        MarketRef(
            id="kalshi:B",
            title="Will Biden run again in 2028?",
            category="POL",
            end_date=datetime(2028, 6, 1, tzinfo=UTC),
        ),
    ]

    pairs = find_candidate_pairs(pm, ks, excluded_pairs=set())
    ids = {(p[0].id, p[1].id) for p in pairs}
    assert ("polymarket:1", "kalshi:A") in ids
    assert ("polymarket:1", "kalshi:B") not in ids


def test_find_candidate_pairs_respects_date_window():
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Bitcoin 100k",
            category="crypto",
            end_date=datetime(2026, 6, 30, tzinfo=UTC),
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Bitcoin 100k",
            category="CRYPTO",
            end_date=datetime(2028, 1, 1, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs=set())
    assert pairs == []


def test_find_candidate_pairs_skips_excluded():
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Bitcoin 100k",
            category="crypto",
            end_date=datetime(2026, 6, 30, tzinfo=UTC),
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Bitcoin 100k",
            category="CRYPTO",
            end_date=datetime(2026, 7, 5, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs={("polymarket:1", "kalshi:A")})
    assert pairs == []


def test_find_candidate_pairs_at_window_boundary():
    """Exactly 14 days apart should be included; 15 days should be excluded."""
    base = datetime(2026, 6, 30, tzinfo=UTC)
    title = "Bitcoin 100k"
    category_pm = "crypto"
    category_ks = "CRYPTO"

    # Exactly 14 days — should match (strict >)
    pm_14 = [MarketRef(id="pm:1", title=title, category=category_pm, end_date=base)]
    ks_14 = [
        MarketRef(
            id="ks:1",
            title=title,
            category=category_ks,
            end_date=base + timedelta(days=14),
        )
    ]
    pairs_14 = find_candidate_pairs(pm_14, ks_14, excluded_pairs=set())
    assert len(pairs_14) == 1

    # 15 days — should NOT match
    pm_15 = [MarketRef(id="pm:2", title=title, category=category_pm, end_date=base)]
    ks_15 = [
        MarketRef(
            id="ks:2",
            title=title,
            category=category_ks,
            end_date=base + timedelta(days=15),
        )
    ]
    pairs_15 = find_candidate_pairs(pm_15, ks_15, excluded_pairs=set())
    assert pairs_15 == []


def test_find_candidate_pairs_requires_keyword_overlap():
    """Same category and date window but no shared keywords — no pairs."""
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Bitcoin price prediction",
            category="crypto",
            end_date=datetime(2026, 6, 30, tzinfo=UTC),
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Ethereum network upgrade",
            category="CRYPTO",
            end_date=datetime(2026, 7, 5, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs=set())
    assert pairs == []


def test_find_candidate_pairs_skips_unmappable_category():
    """Market with unknown category is dropped."""
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Bitcoin 100k",
            category="UNKNOWN_XYZ",
            end_date=datetime(2026, 6, 30, tzinfo=UTC),
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Bitcoin 100k",
            category="CRYPTO",
            end_date=datetime(2026, 7, 5, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs=set())
    assert pairs == []


def test_find_candidate_pairs_skips_missing_end_date():
    """Market with end_date=None is dropped."""
    pm = [
        MarketRef(
            id="polymarket:1",
            title="Bitcoin 100k",
            category="crypto",
            end_date=None,
        ),
    ]
    ks = [
        MarketRef(
            id="kalshi:A",
            title="Bitcoin 100k",
            category="CRYPTO",
            end_date=datetime(2026, 7, 5, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs=set())
    assert pairs == []


def test_find_candidate_pairs_empty_inputs():
    """Empty market lists return empty pairs (realistic: API outage, no open markets)."""
    ref = MarketRef(
        id="polymarket:1",
        title="Test",
        category="crypto",
        end_date=datetime(2026, 6, 30, tzinfo=UTC),
    )
    assert find_candidate_pairs([], [], set()) == []
    assert find_candidate_pairs([ref], [], set()) == []
    assert find_candidate_pairs([], [ref], set()) == []
