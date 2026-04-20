"""Tests for the shared matcher prompt-building module."""

from predmarket_bot.matcher.prompt import build_user_content


def test_build_user_content_contains_all_pairs():
    """Happy-path: both PM and KS titles for each pair appear in the output."""
    pairs = [
        (
            "Will BTC hit 100k?",
            "BTC 100k Jul 2026",
            {"category": "crypto", "end_date": "2026-07-31"},
            {"category": "crypto", "end_date": "2026-07-31"},
        ),
        (
            "Trump wins presidency 2028",
            "Trump 2028 winner",
            {"category": "politics", "end_date": "2028-11-15"},
            {"category": "politics", "end_date": "2028-11-15"},
        ),
    ]
    content = build_user_content(pairs)

    # Pair 0: both titles present
    assert "Will BTC hit 100k?" in content
    assert "BTC 100k Jul 2026" in content

    # Pair 1: both titles present
    assert "Trump wins presidency 2028" in content
    assert "Trump 2028 winner" in content

    # Structural markers
    assert "--- Pair 0 ---" in content
    assert "--- Pair 1 ---" in content
    assert "2 market pairs" in content


def test_build_user_content_empty_pairs():
    """Empty input must not raise and must mention '0 market pairs'."""
    content = build_user_content([])
    assert "0 market pairs" in content
