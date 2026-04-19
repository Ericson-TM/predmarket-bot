CREATE TABLE IF NOT EXISTS markets (
    id              TEXT PRIMARY KEY,
    platform        TEXT NOT NULL,
    external_id     TEXT NOT NULL,
    title           TEXT NOT NULL,
    subtitle        TEXT,
    category        TEXT,
    outcomes        TEXT NOT NULL,
    end_date        TIMESTAMP,
    raw             TEXT NOT NULL,
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    TIMESTAMP,
    is_closed       BOOLEAN DEFAULT FALSE,
    UNIQUE(platform, external_id)
);

CREATE INDEX IF NOT EXISTS idx_markets_platform_category ON markets(platform, category);
CREATE INDEX IF NOT EXISTS idx_markets_end_date ON markets(end_date);
CREATE INDEX IF NOT EXISTS idx_markets_is_closed ON markets(is_closed);

CREATE TABLE IF NOT EXISTS market_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    market_id       TEXT NOT NULL REFERENCES markets(id),
    captured_at     TIMESTAMP NOT NULL,
    yes_price       REAL,
    no_price        REAL,
    yes_bid         REAL,
    yes_ask         REAL,
    volume          REAL,
    liquidity       REAL,
    open_interest   REAL
);

CREATE INDEX IF NOT EXISTS idx_snapshots_market_time ON market_snapshots(market_id, captured_at);

CREATE TABLE IF NOT EXISTS match_candidates (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    polymarket_id   TEXT NOT NULL REFERENCES markets(id),
    kalshi_id       TEXT NOT NULL REFERENCES markets(id),
    classification  TEXT NOT NULL,
    confidence      REAL NOT NULL,
    reasoning       TEXT,
    evaluated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    model           TEXT,
    UNIQUE(polymarket_id, kalshi_id)
);

CREATE INDEX IF NOT EXISTS idx_candidates_classification ON match_candidates(classification, confidence);

CREATE TABLE IF NOT EXISTS opportunities (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id          INTEGER NOT NULL REFERENCES match_candidates(id),
    detected_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    peak_spread_pct       REAL,
    peak_spread_at        TIMESTAMP,
    profitable_after_fees BOOLEAN,
    resolution_outcome    TEXT,
    notes                 TEXT,
    UNIQUE(candidate_id)
);
