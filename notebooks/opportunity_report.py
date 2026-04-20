"""Phase 0 Opportunity Report — run manually after 2-3 weeks of data collection.

Usage:
    uv run --extra analysis marimo edit notebooks/opportunity_report.py

Or as plain script:
    uv run --extra analysis python notebooks/opportunity_report.py
"""

import os
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import text

from predmarket_bot.analyzer.fees import is_profitable_after_fees
from predmarket_bot.analyzer.spread import SnapshotPoint, compute_peak_spread
from predmarket_bot.db.session import get_engine

DB_PATH = os.environ.get("DB_PATH", "./data/predmarket.db")
POSITION_USD = 100.0


def main() -> None:
    engine = get_engine(DB_PATH)

    with engine.connect() as conn:
        candidates = pd.read_sql(
            """SELECT c.id, c.polymarket_id, c.kalshi_id, c.classification,
                      c.confidence, c.reasoning, c.evaluated_at,
                      mp.title AS pm_title, mk.title AS ks_title,
                      mp.end_date AS pm_end_date, mk.end_date AS ks_end_date
               FROM match_candidates c
               JOIN markets mp ON mp.id = c.polymarket_id
               JOIN markets mk ON mk.id = c.kalshi_id""",
            conn,
        )

    print(f"\n=== Phase 0 Report — {datetime.now(UTC).isoformat()} ===\n")
    print(f"Total candidates evaluated: {len(candidates)}")
    print(f"  match: {(candidates.classification == 'match').sum()}")
    print(f"  no_match: {(candidates.classification == 'no_match').sum()}")
    print(f"  uncertain: {(candidates.classification == 'uncertain').sum()}")

    matches = candidates[candidates.classification == "match"].copy()
    high_conf = matches[matches.confidence >= 0.8]
    print(f"\nHigh-confidence matches (>=0.8): {len(high_conf)}")
    if len(high_conf) == 0:
        print("No high-confidence matches. Strategy may need revisit.")
        return

    rows = []
    with engine.connect() as conn:
        for _, row in high_conf.iterrows():
            pm_snaps = _load_snapshots(conn, row.polymarket_id)
            ks_snaps = _load_snapshots(conn, row.kalshi_id)
            peak_pct, peak_at = compute_peak_spread(pm_snaps, ks_snaps)
            profitable = is_profitable_after_fees(peak_pct, POSITION_USD)
            rows.append(
                {
                    "candidate_id": row.id,
                    "pm_title": row.pm_title[:60],
                    "ks_title": row.ks_title[:60],
                    "confidence": row.confidence,
                    "peak_spread_pct": round(peak_pct, 2),
                    "profitable": profitable,
                    "peak_at": peak_at,
                }
            )

    report = pd.DataFrame(rows).sort_values("peak_spread_pct", ascending=False)
    print("\n=== Top 20 Opportunities ===")
    print(report.head(20).to_string(index=False))

    profitable_count = report["profitable"].sum()
    print(f"\nProfitable after fees: {profitable_count} / {len(report)}")

    print("\n=== Exit Criteria Check ===")
    criteria = {
        "≥10 opportunities": len(report) >= 10,
        "≥5 profitable_after_fees": profitable_count >= 5,
        "≥1 peak_spread > 3%": (report["peak_spread_pct"] > 3.0).any(),
    }
    for k, passed in criteria.items():
        print(f"  [{'PASS' if passed else 'FAIL'}] {k}")

    all_passed = all(criteria.values())
    recommendation = "Proceed to Phase 1" if all_passed else "Review strategy before Phase 1"
    print(f"\nRECOMMENDATION: {recommendation}")


def _load_snapshots(conn, market_id: str) -> list[SnapshotPoint]:
    rows = conn.execute(
        text("""SELECT captured_at, yes_price FROM market_snapshots
                WHERE market_id = :id AND yes_price IS NOT NULL
                ORDER BY captured_at"""),
        {"id": market_id},
    ).fetchall()
    result = []
    for r in rows:
        ts = r.captured_at
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        result.append(SnapshotPoint(ts=ts, yes_price=float(r.yes_price)))
    return result


if __name__ == "__main__":
    main()
