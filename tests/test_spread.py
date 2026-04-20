from datetime import UTC, datetime

from predmarket_bot.analyzer.spread import SnapshotPoint, compute_peak_spread


def test_compute_peak_spread_finds_max():
    pm_snaps = [
        SnapshotPoint(ts=datetime(2026, 4, 1, tzinfo=UTC), yes_price=0.50),
        SnapshotPoint(ts=datetime(2026, 4, 2, tzinfo=UTC), yes_price=0.55),
        SnapshotPoint(ts=datetime(2026, 4, 3, tzinfo=UTC), yes_price=0.60),
    ]
    ks_snaps = [
        SnapshotPoint(ts=datetime(2026, 4, 1, tzinfo=UTC), yes_price=0.52),
        SnapshotPoint(ts=datetime(2026, 4, 2, tzinfo=UTC), yes_price=0.45),
        SnapshotPoint(ts=datetime(2026, 4, 3, tzinfo=UTC), yes_price=0.58),
    ]
    peak_pct, peak_at = compute_peak_spread(pm_snaps, ks_snaps)
    # on day 2 spread = 0.55 - 0.45 = 0.10 → 10%
    assert abs(peak_pct - 10.0) < 0.01
    assert peak_at == datetime(2026, 4, 2, tzinfo=UTC)


def test_compute_peak_spread_empty_returns_zero():
    peak_pct, peak_at = compute_peak_spread([], [])
    assert peak_pct == 0.0
    assert peak_at is None


def test_compute_peak_spread_no_temporal_overlap():
    pm = [SnapshotPoint(ts=datetime(2026, 1, 1, tzinfo=UTC), yes_price=0.5)]
    ks = [SnapshotPoint(ts=datetime(2026, 6, 1, tzinfo=UTC), yes_price=0.7)]
    peak_pct, peak_at = compute_peak_spread(pm, ks, max_ts_drift_minutes=60)
    assert peak_pct == 0.0
    assert peak_at is None
