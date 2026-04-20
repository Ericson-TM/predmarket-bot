from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class SnapshotPoint:
    ts: datetime
    yes_price: float


def compute_peak_spread(
    pm_snapshots: list[SnapshotPoint],
    ks_snapshots: list[SnapshotPoint],
    max_ts_drift_minutes: int = 90,
) -> tuple[float, datetime | None]:
    """Return (peak_spread_pct, peak_at).

    Aligns snapshots by nearest timestamp within drift tolerance.
    peak_at is the earlier of the two paired timestamps
    (pm.ts if pm.ts <= nearest.ts else nearest.ts) — the "conservative"
    timestamp where the spread was observable on both sides.
    """
    if not pm_snapshots or not ks_snapshots:
        return 0.0, None

    max_drift = timedelta(minutes=max_ts_drift_minutes)
    best_pct = 0.0
    best_at: datetime | None = None

    ks_sorted = sorted(ks_snapshots, key=lambda s: s.ts)
    for pm in pm_snapshots:
        nearest = min(ks_sorted, key=lambda s: abs(s.ts - pm.ts))
        if abs(nearest.ts - pm.ts) > max_drift:
            continue
        spread_pct = abs(pm.yes_price - nearest.yes_price) * 100
        if spread_pct > best_pct:
            best_pct = spread_pct
            best_at = pm.ts if pm.ts <= nearest.ts else nearest.ts

    return best_pct, best_at
