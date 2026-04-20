# Prediction Market Bot — Phase 0 Design

**Status:** Draft for review
**Date:** 2026-04-19
**Author:** Eric Lieberwirth (w/ Claude)
**Project path:** `C:/Eric/predmarket-bot` (tbd)

## 1. Ziel & Motivation

Validieren, ob **Cross-Venue Prediction Market Arbitrage** (Polymarket ↔ Kalshi) ein profitables Strategie-Fundament bieten kann, **bevor** ein vollwertiger Trading-Bot gebaut wird.

Phase 0 ist **reine Opportunity-Research**: Daten sammeln, semantisch äquivalente Marktpaare mittels Claude identifizieren, Preis-Spreads tracken, und am Ende datengetrieben entscheiden ob sich weitere Phasen lohnen.

**Nicht-Ziel in Phase 0:** Kein Trading, kein Wallet, keine Orderbook-Execution, kein Realtime-Alerting. Auch kein Multi-Outcome-Matching und keine Intra-Market Mispricing-Detection.

## 2. Phasen-Roadmap (Kontext)

| Phase | Ziel | Wann |
|---|---|---|
| **0 — Opportunity Research** | Beweisen dass genug Opportunities existieren | **Dieses Dokument** |
| 1 — Paper Trading | Bot simuliert Orders gegen Live-Preise, misst hypothetischen P&L | Nach Phase 0, wenn Exit-Kriterien positiv |
| 2 — Realtime mit Pre-Filter | Claude als Realtime-Analyst, deterministischer Pre-Filter vorweg | Nach 4-6 Wochen profitabler Paper-Trading-Phase 1 |
| 3 — Echtes Geld | Start mit ≤ $500 Kapital, konservative Safety-Caps | Frühestens 3-4 Monate nach Start |

Jede Phase hat eigene Spec + Implementation Plan. Phase 0 wird so gebaut, dass die Module in Phase 1 wiederverwendbar sind.

## 3. Architektur-Übersicht

### 3.1 Ansatz: Monolith-Lite

Ein Python-Paket, drei interne Module, ein Container, SQLite-Datei. Keine externen Services außer den APIs.

```
┌──────────────────────────────────────────────────────────┐
│                  predmarket-bot (Container)              │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐   │
│  │  collector   │  │   matcher    │  │   analyzer    │   │
│  │  (jede h)    │  │  (1x/Tag)    │  │  (on demand)  │   │
│  └──────┬───────┘  └──────┬───────┘  └───────┬───────┘   │
│         └──────────┬──────┴──────────────────┘           │
│                    ▼                                     │
│             ┌─────────────┐                              │
│             │  SQLite DB  │  (persistiertes Volume)      │
│             └─────────────┘                              │
│                                                          │
│  Scheduler: APScheduler (in-process)                     │
└──────────────────────────────────────────────────────────┘
                       │
                       ▼
            ┌──────────────────┐
            │  Polymarket API  │  (Gamma, read-only)
            │  Kalshi API      │  (REST, read-only + Auth)
            │  Anthropic API   │  (Sonnet 4.6)
            └──────────────────┘
```

### 3.2 Tech-Stack

| Layer | Wahl | Begründung |
|---|---|---|
| Sprache | Python 3.12 | Beste SDK-Unterstützung, Data-Science-Stack |
| HTTP | `httpx` (async) | Modern, sync+async, für Rate-Limit-Pacing |
| DB | SQLite + SQLAlchemy Core | Zero-Setup, ACID, trivialer Upgrade auf Postgres |
| Scheduling | `APScheduler` | In-Process, kein Redis/Celery nötig |
| Claude API | `anthropic` SDK mit Prompt Caching | Kostensparer für Batch-Matcher |
| Analyse | `pandas` + marimo/jupyter | Ad-hoc Auswertung |
| Packaging | `uv` | Schnell, lockfile, modern |
| Config | `pydantic-settings` + `.env` | Type-safe |
| Logging | `structlog` JSON | Maschinell auswertbar |
| Container | Docker (einzelnes Image) | Coolify-kompatibel |

### 3.3 Bewusste YAGNI-Ausschlüsse

- Redis, RabbitMQ, Celery
- FastAPI / Web-UI / Dashboard
- Prometheus/Grafana/OTEL
- Multi-Container-Setup
- Alembic-Migrations (erst ab Phase 1)

### 3.4 Ordner-Struktur

```
predmarket-bot/
├── src/predmarket_bot/
│   ├── collector/       # Polymarket + Kalshi Scraper
│   ├── matcher/         # Claude-based Semantic Matcher
│   ├── analyzer/        # Notebook-Scripts + Helpers
│   ├── db/              # SQLAlchemy Models + Session + schema.sql
│   ├── clients/         # polymarket.py, kalshi.py, claude.py
│   ├── config.py
│   └── main.py          # Entry-Point, startet Scheduler
├── notebooks/           # Ad-hoc Analysen
├── tests/
│   └── fixtures/        # Reale API-Responses als JSON
├── Dockerfile
├── docker-compose.yml   # Lokales Testen
├── pyproject.toml
├── uv.lock
└── .env.example
```

## 4. Komponenten

### 4.1 `collector/` — Data Collection

Alle 60 Minuten: offene Märkte von beiden Plattformen fetchen, snapshot schreiben.

**Polymarket-Collector** (`collector/polymarket.py`)
- Quelle: **Gamma Markets API** (`gamma-api.polymarket.com`)
- Endpoint: `/markets?active=true&closed=false` (paginiert, ~2000 Märkte)
- Auth: keine (read-only)
- Felder: `id`, `question`, `slug`, `outcomes`, `outcomePrices`, `volume`, `liquidity`, `endDate`, `category`
- Rate-Limit: keine dokumentiert, wir bleiben bei 5 req/s

**Kalshi-Collector** (`collector/kalshi.py`)
- Quelle: `trading-api.kalshi.com/trade-api/v2`
- Auth: API-Key (kostenloser Account, read-only-Permission)
- Endpoint: `/markets?status=open` (paginiert)
- Felder: `ticker`, `title`, `subtitle`, `yes_ask`, `yes_bid`, `no_ask`, `no_bid`, `volume`, `open_interest`, `close_time`, `event_ticker`
- Rate-Limit: 10 req/s (Read)

**Output:** Upsert in `markets`, append in `market_snapshots`.

### 4.2 `matcher/` — Semantic Matching via Claude

Einmal täglich (04:30 UTC): alle offenen PM-Märkte × alle offenen Kalshi-Märkte → semantisch äquivalente Paare finden.

**Workflow:**

1. **Pre-Filter (deterministisch):**
   - Kategorie-Mapping (z.B. Kalshi `POL` ↔ Polymarket `politics`)
   - `end_date` ±14 Tage
   - min. 1 gemeinsames Keyword im Titel (nach Stopword-Removal)
   - Skip bereits klassifizierter Paare (via `match_candidates`)
   - Output: ~500-2000 Kandidaten-Paare

2. **Batch-Analyse:**
   - 30 Paare pro Claude-Call (Sonnet 4.6)
   - Prompt Caching für System-Prompt (Regeln, Beispiele, JSON-Schema)
   - Parallel max 3 Calls (Rate-Limit-Schutz)

3. **Prompt-Struktur:**
   ```
   [cached] System: Matching-Regeln, Few-Shot-Beispiele, JSON-Schema,
                    Scoring-Rubrik (0.9 = identisch, 0.7 = gleiches Event
                    unterschiedliche Formulierung, 0.5 = verwandt aber
                    unterschiedliche Resolution-Kriterien, <0.5 = no match)
   User: 30 Paare mit Titeln + Metadata, Format zurückgeben: JSON-Array
         mit classification, confidence, reasoning, similarities[],
         differences[]
   ```

4. **Resultat-Persistierung:**
   - Alle Klassifizierungen → `match_candidates`
   - Wenn `classification='match' AND confidence>=0.8` → zusätzlich `opportunities`

**Kosten-Caching:** Ein Paar das bereits als `no_match` klassifiziert wurde wird nicht erneut bewertet (bis sich Titel ändern).

### 4.3 `analyzer/` — Post-Hoc Analyse

Read-Only. Wird manuell aus Notebooks ausgeführt.

**`notebooks/opportunity_report.py`** berechnet pro Opportunity:
- Peak Spread % über Lebensdauer
- Profitabel nach Fees? (Polymarket: 0% maker / 2% taker; Kalshi: 7¢/contract)
- Dauer des profitablen Fensters
- Resolution-Outcome (`polymarket_wins` / `kalshi_wins` / `both_agreed` / `diverged`)

Output: Markdown-Report + Charts.

### 4.4 Kommunikation zwischen Komponenten

**Keine direkte.** Alle lesen/schreiben dieselbe SQLite-Datei. Keine Queues, keine Events, keine IPC. Scheduler startet Jobs, Jobs terminieren nach DB-Commit.

## 5. Daten-Modell (SQLite)

### 5.1 Tabellen

**`markets` — Stammdaten (deduped)**
```sql
CREATE TABLE markets (
    id              TEXT PRIMARY KEY,        -- "polymarket:0x..." oder "kalshi:TICKER-123"
    platform        TEXT NOT NULL,           -- 'polymarket' | 'kalshi'
    external_id     TEXT NOT NULL,
    title           TEXT NOT NULL,
    subtitle        TEXT,
    category        TEXT,
    outcomes        TEXT NOT NULL,           -- JSON
    end_date        TIMESTAMP,
    raw             TEXT NOT NULL,           -- JSON Raw-API-Response
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    TIMESTAMP,
    is_closed       BOOLEAN DEFAULT FALSE,
    UNIQUE(platform, external_id)
);
CREATE INDEX idx_markets_platform_category ON markets(platform, category);
CREATE INDEX idx_markets_end_date ON markets(end_date);
```

**`market_snapshots` — Preise als Zeitreihe**
```sql
CREATE TABLE market_snapshots (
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
CREATE INDEX idx_snapshots_market_time ON market_snapshots(market_id, captured_at);
```

**`match_candidates` — Alle von Claude bewerteten Paare**
```sql
CREATE TABLE match_candidates (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    polymarket_id   TEXT NOT NULL REFERENCES markets(id),
    kalshi_id       TEXT NOT NULL REFERENCES markets(id),
    classification  TEXT NOT NULL,           -- 'match' | 'no_match' | 'uncertain'
    confidence      REAL NOT NULL,
    reasoning       TEXT,
    evaluated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    model           TEXT,
    UNIQUE(polymarket_id, kalshi_id)
);
CREATE INDEX idx_candidates_classification ON match_candidates(classification, confidence);
```

**`opportunities` — Confirmed Matches mit Outcome-Tracking**
```sql
CREATE TABLE opportunities (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id          INTEGER NOT NULL REFERENCES match_candidates(id),
    detected_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    peak_spread_pct       REAL,
    peak_spread_at        TIMESTAMP,
    profitable_after_fees BOOLEAN,
    resolution_outcome    TEXT,              -- 'polymarket_wins' | 'kalshi_wins' | 'both_agreed' | 'diverged'
    notes                 TEXT,
    UNIQUE(candidate_id)
);
```

### 5.2 Schema-Entscheidungen

- **`raw` JSON-Blob speichern** — Disk ist billig, wir wollen später sicher Felder die wir jetzt nicht extrahiert haben
- **Snapshots statt In-Place-Update** — Zeitreihe ist für Phase-1-Backtesting essentiell
- **`match_candidates` separat von `opportunities`** — auch `no_match` speichern, vermeidet Duplicate Claude-Calls + ermöglicht Matcher-Qualitäts-Evaluation
- **Keine User/Auth** — Single-Tenant-Bot
- **SQLAlchemy Core statt ORM** — schneller, reicht für Phase 0

### 5.3 Erwartete Größe nach 3 Wochen

| Tabelle | Rows | Größe |
|---|---|---|
| `markets` | ~3.000 | ~10 MB (wegen `raw`) |
| `market_snapshots` | ~1.5M (3k × 24h × 21d) | ~180 MB |
| `match_candidates` | 2.000-5.000 | <2 MB |
| `opportunities` | 20-200 | <100 KB |

Total: <250 MB. SQLite handled das problemlos.

### 5.4 Migrations

Phase 0: `CREATE TABLE IF NOT EXISTS` aus `schema.sql` bei Start, idempotent. Alembic erst ab Phase 1.

## 6. Scheduling & Daten-Flow

### 6.1 Scheduled Jobs

| Job | Cron | Dauer | Aufgabe |
|---|---|---|---|
| `collect_polymarket` | stündlich :03 | ~30-60s | Fetch + upsert + snapshot |
| `collect_kalshi` | stündlich :07 | ~20-40s | Analog |
| `run_matcher` | täglich 04:30 UTC | ~5-15 min | Pre-Filter → Batches → Claude → Write |
| `mark_closed` | stündlich :00 | ~5s | `end_date < NOW()` → `is_closed=TRUE` |
| `heartbeat_log` | alle 15 min | <1s | Liveness-Signal |

Zeitliche Versetzung der Collectors → keine Burst-Konflikte.

### 6.2 Ein kompletter Zyklus

```
Stunde X:
  :00  mark_closed
  :03  collect_polymarket
  :07  collect_kalshi
  :15  heartbeat
  :30  heartbeat
  :45  heartbeat

Täglich 04:30 UTC:
  run_matcher
    ├─ Lade offene Markets beider Plattformen
    ├─ Pre-Filter: Kategorie + Date ±14d + Keyword + not-classified
    ├─ Batches à 30 Paare → Sonnet 4.6 (parallel max 3)
    ├─ Persist match_candidates + opportunities
    └─ Log-Summary (Kandidaten, Matches, API-Kosten)
```

### 6.3 Concurrency

- APScheduler `max_instances=1` pro Job — keine Überlappung
- SQLite WAL-Mode — Reader blockieren Writer nicht
- HTTP-Calls innerhalb Job: asyncio parallel

### 6.4 Budget Cap

```
CLAUDE_DAILY_USD_CAP=2.00
CLAUDE_MONTHLY_USD_CAP=50.00
```

Matcher trackt Kosten live via Anthropic-Response-Token-Counts, stoppt Batches bei Cap-Erreichen. **Pre-flight Estimate** vor jedem Run — bei unzureichendem Budget: Run-Abbruch mit Log.

### 6.5 Graceful Shutdown

SIGTERM → 30s Zeit für laufenden Job → DB-Commit → Exit. Verpasste Runs werden **nicht** nachgeholt (max. 1 Stunden-Snapshot Verlust, akzeptabel).

## 7. Error-Handling & Edge-Cases

### 7.1 Prediction-Market-Edge-Cases

| Case | Behandlung |
|---|---|
| Multi-Outcome Markets (>2 Outcomes) | Phase 0: nur Binary YES/NO matchen. Multi-Outcome markiert, skipped im Pre-Filter. |
| 0 Liquidity / Single-Sided | Snapshot geschrieben, im Pre-Filter ausgefiltert |
| Stale Markets (48h ohne Preisbewegung) | Niedrig priorisiert im Matcher |
| Resolved-But-Open (Event passiert, Markt offen >24h) | Warning loggen, manueller Review |
| Duplicate Markets | `UNIQUE(platform, external_id)` in DB; Matcher-Prompt weist auf Möglichkeit hin |
| Resolution Mismatch (PM YES, Kalshi NO) | `resolution_outcome='diverged'` — **wichtige Info** für Phase 1 |

### 7.2 API-Edge-Cases

| Problem | Mitigation |
|---|---|
| Kalshi Schema-Änderungen | `raw` JSON speichern; Pydantic `extra='allow'`; Parse-Errors pro Markt loggen, Job weiter |
| Polymarket Gamma vs CLOB | Phase 0: nur Gamma. CLOB erst wenn echte Orderbooks für Trading nötig |
| Kalshi Auth-Token-Expiry | Refresh in Client, 401-Retry, bei wiederholtem 401 ERROR-Log |
| Silent Field-Removal | Pydantic mit `Optional` + Log-Warning bei `None` kritischer Felder |
| Pagination-Fehler | Pro Page committen, failed Pages am Ende re-fetchen, verlorene Markets loggen |
| HTTP 429 / 5xx | Exponential Backoff max 3 retries, dann Job-Abort |

### 7.3 Claude-Matching-Edge-Cases

| Problem | Mitigation |
|---|---|
| Halluzination | Strukturierter Prompt: Claude muss 2-3 Gemeinsamkeiten + 2-3 Unterschiede nennen |
| Overconfidence | Scoring-Rubrik im System-Prompt mit Ankern; Matches mit `confidence >= 0.9` → manueller Spot-Check |
| Invalid JSON | `response_format=json`; 1 Retry mit explicit hint; dann Batch skip |
| Context Overflow | Batch 30 Paare × ~300 Tokens = ~9k Tokens (weit unter Limit); Safety-Check abort bei >50k |
| Rate-Limit Claude | Parallel max 3; Backoff bei 429; Batch-Verkleinerung bei wiederholtem 429 |
| Kostenexplosion durch Bug | Daily Cap + Pre-flight Estimate |

### 7.4 Operational

| Risiko | Mitigation |
|---|---|
| SQLite-Corruption | WAL-Mode; `PRAGMA integrity_check` im Heartbeat 1x/Tag; bei Fehler: Alert, kein Auto-Fix |
| Disk Full | Estimated 250MB nach 3 Wochen — kein Problem. Alert wenn `/data` <1GB free. `VACUUM` monatlich. |
| Credentials in Logs | structlog-Prozessor strippt `api_key`/`private_key`/`token`/`authorization` |
| Coolify Restart | Idempotente Jobs (upsert, append); verpasste Runs nicht nachgeholt |
| Zeitzone-Drift | Alles UTC in DB; APScheduler `timezone='UTC'`; Konversion nur in Analyzer |

### 7.5 Bewusst **NICHT** behandelt (YAGNI)

- Automatische Self-Healing → Bot stirbt, Mensch schaut
- Distributed Tracing → structlog reicht
- Circuit Breakers → simple Retries reichen
- Dead-Letter-Queues → manuelle Triage

### 7.6 Incident-Playbook

**"Bot hat 24h nicht geloggt":** `docker logs` → SIGKILL/OOM prüfen → Coolify Redeploy.

**"Claude-Kosten zu hoch":** Logs grep `budget_cap_reached` → `match_candidates` prüfen (zu große Batches?) → `CLAUDE_DAILY_USD_CAP` senken, redeploy.

**"Keine neuen Opportunities in X Tagen":** Query `match_candidates` (läuft Matcher?) → Query `markets` (werden Snapshots geschrieben?) → Matcher-Prompt zu streng?

## 8. Testing-Strategie

### 8.1 Test-Pyramide

- **Unit (~30-50 Tests):** Parser, Filter-Logik, Pricing, Budget-Tracker, DB-Models
- **Integration (~10-15 Tests):** Clients gegen gemockten HTTP-Server (`respx`)
- **E2E (1-2 Tests):** Full-Pipeline mit In-Memory-SQLite + alle Clients gemockt (<5s)

### 8.2 Matcher-Tests (Special Case)

- `test_matcher_prompt.py` — Snapshot-Test für Prompt-Korrektheit
- **Keine Live-Claude-Calls in CI** (kostet Geld, flaky)
- **Einmalige manuelle Validation** gegen Golden-Set (10 Paare: 5 klare Matches, 5 klare Non-Matches) vor erstem Produktiv-Run

### 8.3 Nicht getestet (bewusst)

- Claude-Inhalts-Qualität → manuelle `match_candidates`-Spotchecks
- Scheduler-Timing → APScheduler ist selbst gut getestet
- SQLite selbst

### 8.4 CI-Setup

- Gitea CI (konsistent mit bl-schliessfach-v2)
- Workflow: `lint → type-check → unit → integration → e2e`
- Tools: `ruff`, `mypy`, `pytest`
- Pre-commit-Hooks lokal: `ruff check` + `ruff format`

## 9. Deployment

### 9.1 Dockerfile (Multi-Stage)

```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
RUN pip install uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY src/ ./src/
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
VOLUME /data
CMD ["python", "-m", "predmarket_bot.main"]
```

### 9.2 Coolify-Deployment

- Git-Repo: Gitea `EL_Bueroservice/predmarket-bot`
- Persistent Volume: `/data` für SQLite-Datei
- Kein Ingress (keine HTTP-API in Phase 0)
- Environment:
  ```
  ANTHROPIC_API_KEY=sk-ant-...
  KALSHI_API_KEY=...
  CLAUDE_DAILY_USD_CAP=2.00
  CLAUDE_MONTHLY_USD_CAP=50.00
  LOG_LEVEL=INFO
  DB_PATH=/data/predmarket.db
  ```

### 9.3 Backups

- SQLite-File-Backup **täglich 05:00 UTC** via `VACUUM INTO /backup/...`
- 7 Tage Retention
- Transient — keine `_archiv/`-Regel nötig (Phase 0 ist keine Produktiv-Daten)

### 9.4 Secrets

- Keine Secrets im Git
- `.env.example` mit Dummy-Werten gecommitted als Doku
- Kalshi-Key: read-only Permission (minimal Blast-Radius bei Leak)

## 10. Betrieb

### 10.1 Daily Ops (~5 min)

- Coolify-Log-Check: Heartbeat vorhanden?

### 10.2 Weekly Ops (~30 min, Sonntags)

- Spot-Check: 3-5 zufällige `match_candidates WHERE classification='match'` manuell verifizieren
- `notebooks/weekly_report.py` ausführen

### 10.3 Kosten-Budget Phase 0

- Runtime-API: **<$5 total** über 3 Wochen (Sonnet 4.6, Batch 1x/Tag, Prompt Caching)
- Entwicklung: **~6-10h** über Max Plan (getrennt vom Runtime-Billing)
- Infrastructure: existierender Hetzner/Coolify, ~0 marginal

## 11. Phase-0 Exit-Kriterien

Nach 2-3 Wochen entscheiden:

### 11.1 Phase 1 starten wenn

- ≥ 10 `opportunities` insgesamt
- davon ≥ 5 mit `profitable_after_fees = TRUE`
- Matcher-Präzision im Spot-Check ≥ 80% (min. 4 von 5 Matches korrekt)
- ≥ 1 Opportunity mit Peak-Spread > 3% und Dauer > 6h (zeigt: realistisch tradebar)

### 11.2 Strategie neu denken wenn

- < 3 Opportunities total
- Präzision < 50%
- Alle profitablen Opportunities < 1h offen (zu schnell für unseren Ansatz)

### 11.3 Abbrechen wenn

- 0 Opportunities nach 3 Wochen UND Datenqualität schlecht

## 12. Offene Fragen / Assumptions

- **Kalshi Account:** Eric registriert kostenlosen Account + holt read-only API-Key (außerhalb dieser Spec)
- **Kategorie-Mapping PM ↔ Kalshi:** Initiales Mapping manuell in `pre_filter.py` — kann später ML-basiert werden
- **Genaue Matching-Regeln im Claude-Prompt:** Werden während Implementation iteriert, Golden-Set-Validation vor Produktiv
- **Gitea-Repo-Name:** Vorschlag `predmarket-bot`, final bei Plan-Erstellung

## 13. Nächster Schritt

Nach User-Review dieses Specs: Übergabe an `superpowers:writing-plans` Skill für Implementation Plan mit konkreten TDD-Schritten.
