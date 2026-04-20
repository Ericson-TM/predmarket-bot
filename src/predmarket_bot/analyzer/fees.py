POLYMARKET_TAKER_FEE_PCT = 2.0
KALSHI_PER_CONTRACT_FEE_USD = 0.07


def is_profitable_after_fees(
    spread_pct: float,
    position_usd: float,
) -> bool:
    """Rough break-even check for a 2-legged cross-venue arbitrage position.

    Assumes ~$1 per contract pricing on Kalshi (approx_contracts = position_usd).
    This is a lower-bound estimate for Kalshi fees — more precise fee modeling is Phase-1 work.
    Polymarket fee is charged proportionally on the position size.
    """
    gross_profit_usd = position_usd * spread_pct / 100.0
    polymarket_fee = position_usd * POLYMARKET_TAKER_FEE_PCT / 100.0
    # approx_contracts = position_usd assumes ~$1 contract pricing; lower-bound fee estimate
    approx_contracts = position_usd  # Kalshi contracts priced ~$0.01-$1, take upper-bound estimate
    kalshi_fee = approx_contracts * KALSHI_PER_CONTRACT_FEE_USD
    total_fees = polymarket_fee + kalshi_fee
    return gross_profit_usd > total_fees
