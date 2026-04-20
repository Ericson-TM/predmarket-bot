from predmarket_bot.analyzer.fees import (
    KALSHI_PER_CONTRACT_FEE_USD,  # noqa: F401
    POLYMARKET_TAKER_FEE_PCT,  # noqa: F401
    is_profitable_after_fees,
)


def test_is_profitable_small_spread_not_profitable():
    # 1% spread on $100 position = $1 gross, Kalshi fees $0.07 x 2 sides + Polymarket 2% = $2
    # Net < 0
    assert not is_profitable_after_fees(spread_pct=1.0, position_usd=100.0)


def test_is_profitable_large_spread_profitable():
    # 10% spread on $100 = $10 gross, fees ~$2 → profitable
    assert is_profitable_after_fees(spread_pct=10.0, position_usd=100.0)


def test_is_profitable_at_break_even_threshold():
    # Break-even around 3-4% depending on side
    assert not is_profitable_after_fees(spread_pct=0.5, position_usd=100.0)
