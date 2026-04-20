# Prediction Market Bot — Phase 0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a read-only data-collection bot that tracks Polymarket + Kalshi markets hourly, uses Claude once daily to find semantically equivalent market pairs, and stores opportunities for later analysis — validating whether arbitrage between these venues is viable before building a real trading bot.

**Architecture:** Python 3.12 monolith, one Docker container on Coolify, SQLite persistent volume, APScheduler in-process, three internal modules (collector, matcher, analyzer), read-only API access to Polymarket/Kalshi/Anthropic.

**Tech Stack:** Python 3.12, uv, httpx (async), SQLAlchemy Core, APScheduler, anthropic SDK (with prompt caching), structlog, pydantic-settings, pytest + respx, ruff + mypy, Docker, Coolify, Gitea.

**Spec:** `C:/Eric/docs/superpowers/specs/2026-04-19-predmarket-bot-phase0-design.md`

**Project root (to be created):** `C:/Eric/predmarket-bot/`

---

## File Structure Overview

```
predmarket-bot/
├── pyproject.toml
├── uv.lock
├── .python-version
├── .gitignore
├── .env.example
├── README.md
├── Dockerfile
├── .dockerignore
├── docker-compose.yml
├── .github/workflows/ci.yml
├── src/predmarket_bot/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── logging_setup.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── schema.sql
│   │   └── session.py
│   ├── clients/
│   │   ├── __init__.py
│   │   ├── polymarket.py
│   │   ├── kalshi.py
│   │   └── claude.py
│   ├── collector/
│   │   ├── __init__.py
│   │   ├── polymarket_job.py
│   │   └── kalshi_job.py
│   ├── matcher/
│   │   ├── __init__.py
│   │   ├── pre_filter.py
│   │   ├── prompt.py
│   │   └── job.py
│   ├── analyzer/
│   │   ├── __init__.py
│   │   ├── spread.py
│   │   └── fees.py
│   └── jobs/
│       ├── __init__.py
│       └── maintenance.py        # mark_closed, heartbeat, integrity
├── notebooks/
│   └── opportunity_report.py
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── fixtures/
    │   ├── polymarket_markets.json
    │   ├── kalshi_markets.json
    │   └── claude_match_response.json
    ├── test_config.py
    ├── test_logging_setup.py
    ├── test_db_schema.py
    ├── test_polymarket_client.py
    ├── test_kalshi_client.py
    ├── test_claude_client.py
    ├── test_polymarket_job.py
    ├── test_kalshi_job.py
    ├── test_pre_filter.py
    ├── test_matcher_prompt.py
    ├── test_matcher_job.py
    ├── test_spread.py
    ├── test_fees.py
    ├── test_maintenance_jobs.py
    └── test_pipeline_e2e.py
```

---

## Part A: Foundation

### Task 1: Project Bootstrap

**Files:**
- Create: `C:/Eric/predmarket-bot/pyproject.toml`
- Create: `C:/Eric/predmarket-bot/.python-version`
- Create: `C:/Eric/predmarket-bot/.gitignore`
- Create: `C:/Eric/predmarket-bot/README.md`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/__init__.py`
- Create: `C:/Eric/predmarket-bot/tests/__init__.py`
- Create: `C:/Eric/predmarket-bot/tests/conftest.py`

- [ ] **Step 1: Create project directory + git init**

```bash
mkdir -p C:/Eric/predmarket-bot
cd C:/Eric/predmarket-bot
git init
git branch -M main
```

- [ ] **Step 2: Create `.python-version`**

```
3.12
```

- [ ] **Step 3: Create `.gitignore`**

```
# Python
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
.venv/
venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/

# Project
.env
*.db
*.db-wal
*.db-shm
/data/
/backup/

# Editors
.vscode/
.idea/
*.swp

# OS
.DS_Store
Thumbs.db
```

- [ ] **Step 4: Create `pyproject.toml`**

```toml
[project]
name = "predmarket-bot"
version = "0.1.0"
description = "Prediction market arbitrage opportunity research bot (Phase 0)"
requires-python = ">=3.12"
dependencies = [
    "httpx>=0.27.0",
    "sqlalchemy>=2.0.30",
    "apscheduler>=3.10.4",
    "anthropic>=0.39.0",
    "pydantic>=2.8.0",
    "pydantic-settings>=2.4.0",
    "structlog>=24.2.0",
    "python-dotenv>=1.0.1",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "respx>=0.21.1",
    "ruff>=0.6.0",
    "mypy>=1.11.0",
]
analysis = [
    "pandas>=2.2.0",
    "marimo>=0.8.0",
    "matplotlib>=3.9.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/predmarket_bot"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "N", "UP", "B", "A", "C4", "SIM"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.12"
strict = true
warn_return_any = true
warn_unused_configs = true

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "-ra -q"
```

- [ ] **Step 5: Create package skeleton**

Create `src/predmarket_bot/__init__.py`:
```python
__version__ = "0.1.0"
```

Create `tests/__init__.py` as empty file.

Create `tests/conftest.py`:
```python
import pytest
from pathlib import Path


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"
```

- [ ] **Step 6: Create minimal `README.md`**

```markdown
# predmarket-bot

Prediction market arbitrage opportunity research bot (Phase 0).

## Dev

```bash
uv sync --all-extras
uv run pytest
```

See `docs/` for spec and plan.
```

- [ ] **Step 7: Install and lock dependencies**

```bash
cd C:/Eric/predmarket-bot
uv sync --all-extras
```

Expected: creates `.venv/` and `uv.lock`.

- [ ] **Step 8: Smoke test**

```bash
uv run python -c "import predmarket_bot; print(predmarket_bot.__version__)"
```

Expected output: `0.1.0`

- [ ] **Step 9: Commit**

```bash
cd C:/Eric/predmarket-bot
git add .
git commit -m "chore: bootstrap project skeleton with uv + pyproject"
```

---

### Task 2: Config Module

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/config.py`
- Create: `C:/Eric/predmarket-bot/.env.example`
- Create: `C:/Eric/predmarket-bot/tests/test_config.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_config.py`:
```python
import pytest
from predmarket_bot.config import Settings


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("KALSHI_API_KEY", "kalshi-test")
    monkeypatch.setenv("DB_PATH", "/tmp/test.db")

    s = Settings()

    assert s.anthropic_api_key == "sk-ant-test"
    assert s.kalshi_api_key == "kalshi-test"
    assert s.db_path == "/tmp/test.db"
    assert s.claude_daily_usd_cap == 2.0
    assert s.claude_monthly_usd_cap == 50.0
    assert s.log_level == "INFO"
    assert s.claude_model == "claude-sonnet-4-6"


def test_settings_missing_required_raises(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("KALSHI_API_KEY", raising=False)

    with pytest.raises(Exception):
        Settings()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_config.py -v
```

Expected: `ModuleNotFoundError: No module named 'predmarket_bot.config'`

- [ ] **Step 3: Write config module**

Create `src/predmarket_bot/config.py`:
```python
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str = Field(..., description="Anthropic API key for Claude")
    kalshi_api_key: str = Field(..., description="Kalshi read-only API key")

    claude_model: str = Field(default="claude-sonnet-4-6")
    claude_daily_usd_cap: float = Field(default=2.0, gt=0)
    claude_monthly_usd_cap: float = Field(default=50.0, gt=0)

    db_path: str = Field(default="/data/predmarket.db")
    log_level: str = Field(default="INFO")

    polymarket_base_url: str = Field(default="https://gamma-api.polymarket.com")
    kalshi_base_url: str = Field(default="https://trading-api.kalshi.com/trade-api/v2")

    matcher_batch_size: int = Field(default=30, gt=0, le=100)
    matcher_max_parallel: int = Field(default=3, gt=0, le=10)
    matcher_confidence_threshold: float = Field(default=0.8, ge=0, le=1)
```

- [ ] **Step 4: Create `.env.example`**

```
# Anthropic API (required)
ANTHROPIC_API_KEY=sk-ant-REPLACE

# Kalshi API (required, read-only permission sufficient)
KALSHI_API_KEY=REPLACE

# Claude model + budget
CLAUDE_MODEL=claude-sonnet-4-6
CLAUDE_DAILY_USD_CAP=2.00
CLAUDE_MONTHLY_USD_CAP=50.00

# Storage
DB_PATH=/data/predmarket.db

# Logging
LOG_LEVEL=INFO
```

- [ ] **Step 5: Run test to verify it passes**

```bash
uv run pytest tests/test_config.py -v
```

Expected: `2 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/config.py tests/test_config.py .env.example
git commit -m "feat(config): add pydantic-settings based Settings"
```

---

### Task 3: Logging Setup with Secret Stripping

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/logging_setup.py`
- Create: `C:/Eric/predmarket-bot/tests/test_logging_setup.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_logging_setup.py`:
```python
import json
import logging
from io import StringIO

from predmarket_bot.logging_setup import configure_logging, strip_secrets_processor


def test_strip_secrets_processor_removes_sensitive_keys():
    event = {
        "event": "api call",
        "api_key": "sk-ant-secret",
        "authorization": "Bearer xyz",
        "private_key": "PEM...",
        "token": "abc",
        "safe_field": "visible",
    }
    out = strip_secrets_processor(None, None, event)
    assert out["api_key"] == "[REDACTED]"
    assert out["authorization"] == "[REDACTED]"
    assert out["private_key"] == "[REDACTED]"
    assert out["token"] == "[REDACTED]"
    assert out["safe_field"] == "visible"


def test_configure_logging_emits_json(capsys):
    configure_logging("INFO")
    import structlog
    log = structlog.get_logger()
    log.info("test_event", foo="bar", api_key="secret")

    captured = capsys.readouterr()
    parsed = json.loads(captured.out.strip().split("\n")[-1])
    assert parsed["event"] == "test_event"
    assert parsed["foo"] == "bar"
    assert parsed["api_key"] == "[REDACTED]"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_logging_setup.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Write logging module**

Create `src/predmarket_bot/logging_setup.py`:
```python
import logging
import sys
from typing import Any

import structlog

SENSITIVE_KEYS = frozenset({
    "api_key", "apikey", "api-key",
    "authorization", "auth",
    "private_key", "privatekey", "private-key",
    "token", "access_token", "refresh_token",
    "password", "secret",
})


def strip_secrets_processor(
    logger: Any, method_name: str | None, event_dict: dict[str, Any]
) -> dict[str, Any]:
    for key in list(event_dict.keys()):
        if key.lower() in SENSITIVE_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            strip_secrets_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper())
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/test_logging_setup.py -v
```

Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add src/predmarket_bot/logging_setup.py tests/test_logging_setup.py
git commit -m "feat(logging): add structlog config with secret stripping"
```

---

### Task 4: Database Schema + Session

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/db/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/db/schema.sql`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/db/session.py`
- Create: `C:/Eric/predmarket-bot/tests/test_db_schema.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_db_schema.py`:
```python
from pathlib import Path
from sqlalchemy import text

from predmarket_bot.db.session import init_db, get_engine


def test_init_db_creates_all_tables(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ).fetchall()
    tables = {r[0] for r in rows}

    assert "markets" in tables
    assert "market_snapshots" in tables
    assert "match_candidates" in tables
    assert "opportunities" in tables


def test_init_db_is_idempotent(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    init_db(engine)  # Should not raise


def test_wal_mode_enabled(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)

    with engine.connect() as conn:
        mode = conn.execute(text("PRAGMA journal_mode")).scalar()
    assert mode == "wal"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_db_schema.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Create schema.sql**

Create `src/predmarket_bot/db/schema.sql`:
```sql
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
```

- [ ] **Step 4: Create `db/__init__.py`**

Create `src/predmarket_bot/db/__init__.py`:
```python
from predmarket_bot.db.session import get_engine, init_db

__all__ = ["get_engine", "init_db"]
```

- [ ] **Step 5: Create session.py**

Create `src/predmarket_bot/db/session.py`:
```python
from importlib import resources
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text


def get_engine(db_path: str) -> Engine:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_wal(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    schema_text = resources.files("predmarket_bot.db").joinpath("schema.sql").read_text()
    with engine.begin() as conn:
        for stmt in schema_text.split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(text(stmt))
```

- [ ] **Step 6: Make schema.sql importable as package data**

Add to `pyproject.toml` under `[tool.hatch.build.targets.wheel]`:
```toml
[tool.hatch.build.targets.wheel]
packages = ["src/predmarket_bot"]

[tool.hatch.build.targets.wheel.force-include]
"src/predmarket_bot/db/schema.sql" = "predmarket_bot/db/schema.sql"
```

Re-sync: `uv sync --all-extras`

- [ ] **Step 7: Run tests to verify they pass**

```bash
uv run pytest tests/test_db_schema.py -v
```

Expected: `3 passed`

- [ ] **Step 8: Commit**

```bash
git add src/predmarket_bot/db/ tests/test_db_schema.py pyproject.toml
git commit -m "feat(db): add SQLite schema + session with WAL mode"
```

---

## Part B: API Clients

### Task 5: Polymarket Client

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/clients/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/clients/polymarket.py`
- Create: `C:/Eric/predmarket-bot/tests/fixtures/polymarket_markets.json`
- Create: `C:/Eric/predmarket-bot/tests/test_polymarket_client.py`

- [ ] **Step 1: Create fixture with sample Polymarket response**

Create `tests/fixtures/polymarket_markets.json`:
```json
[
  {
    "id": "0xabc123",
    "question": "Will Bitcoin hit $100k by 2026-06-30?",
    "slug": "bitcoin-100k-2026",
    "outcomes": "[\"Yes\", \"No\"]",
    "outcomePrices": "[\"0.62\", \"0.38\"]",
    "volume": "125000.50",
    "liquidity": "45000.25",
    "endDate": "2026-06-30T23:59:59Z",
    "category": "crypto",
    "active": true,
    "closed": false
  },
  {
    "id": "0xdef456",
    "question": "Will Trump win 2028 election?",
    "slug": "trump-2028",
    "outcomes": "[\"Yes\", \"No\"]",
    "outcomePrices": "[\"0.35\", \"0.65\"]",
    "volume": "500000.00",
    "liquidity": "120000.00",
    "endDate": "2028-11-05T23:59:59Z",
    "category": "politics",
    "active": true,
    "closed": false
  }
]
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_polymarket_client.py`:
```python
import json
from pathlib import Path

import httpx
import pytest
import respx

from predmarket_bot.clients.polymarket import PolymarketClient, PolymarketMarket


@pytest.fixture
def sample_response(fixtures_dir: Path) -> list[dict]:
    return json.loads((fixtures_dir / "polymarket_markets.json").read_text())


@respx.mock
async def test_fetch_open_markets_parses_response(sample_response):
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )
    respx.get("https://gamma-api.polymarket.com/markets", params={"offset": "500"}).mock(
        return_value=httpx.Response(200, json=[])
    )

    client = PolymarketClient(base_url="https://gamma-api.polymarket.com")
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert len(markets) == 2
    m = markets[0]
    assert isinstance(m, PolymarketMarket)
    assert m.external_id == "0xabc123"
    assert m.title == "Will Bitcoin hit $100k by 2026-06-30?"
    assert m.yes_price == 0.62
    assert m.no_price == 0.38
    assert m.category == "crypto"


@respx.mock
async def test_fetch_retries_on_5xx():
    route = respx.get("https://gamma-api.polymarket.com/markets").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, json=[]),
        ]
    )
    client = PolymarketClient(base_url="https://gamma-api.polymarket.com")
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert route.call_count == 3
    assert markets == []


@respx.mock
async def test_fetch_raises_after_max_retries():
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(503)
    )
    client = PolymarketClient(base_url="https://gamma-api.polymarket.com")
    with pytest.raises(httpx.HTTPStatusError):
        await client.fetch_open_markets()
    await client.aclose()
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_polymarket_client.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 4: Create `clients/__init__.py`** (empty file)

- [ ] **Step 5: Implement Polymarket client**

Create `src/predmarket_bot/clients/polymarket.py`:
```python
import asyncio
import json
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

log = structlog.get_logger()

MAX_RETRIES = 3
RETRY_BACKOFF_S = [2, 4, 8]
PAGE_SIZE = 500


@dataclass
class PolymarketMarket:
    external_id: str
    title: str
    slug: str
    category: str | None
    outcomes: list[str]
    yes_price: float | None
    no_price: float | None
    volume: float | None
    liquidity: float | None
    end_date: str | None
    raw: dict[str, Any]


class PolymarketClient:
    def __init__(self, base_url: str, timeout: float = 30.0):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={"User-Agent": "predmarket-bot/0.1"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_open_markets(self) -> list[PolymarketMarket]:
        results: list[PolymarketMarket] = []
        offset = 0
        while True:
            page = await self._fetch_page(offset)
            if not page:
                break
            for raw in page:
                try:
                    results.append(self._parse(raw))
                except (KeyError, ValueError, json.JSONDecodeError) as e:
                    log.warning("polymarket_parse_skip", market_id=raw.get("id"), error=str(e))
            if len(page) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
        return results

    async def _fetch_page(self, offset: int) -> list[dict[str, Any]]:
        params = {"active": "true", "closed": "false", "limit": str(PAGE_SIZE)}
        if offset > 0:
            params["offset"] = str(offset)

        for attempt in range(MAX_RETRIES):
            try:
                resp = await self._client.get("/markets", params=params)
                if resp.status_code >= 500:
                    if attempt == MAX_RETRIES - 1:
                        resp.raise_for_status()
                    await asyncio.sleep(RETRY_BACKOFF_S[attempt])
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError:
                if attempt == MAX_RETRIES - 1:
                    raise
                await asyncio.sleep(RETRY_BACKOFF_S[attempt])
        return []

    @staticmethod
    def _parse(raw: dict[str, Any]) -> PolymarketMarket:
        outcomes = json.loads(raw["outcomes"]) if isinstance(raw["outcomes"], str) else raw["outcomes"]
        prices_raw = raw.get("outcomePrices", "[]")
        prices = json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw

        yes_price = float(prices[0]) if len(prices) > 0 else None
        no_price = float(prices[1]) if len(prices) > 1 else None

        return PolymarketMarket(
            external_id=str(raw["id"]),
            title=raw["question"],
            slug=raw.get("slug", ""),
            category=raw.get("category"),
            outcomes=outcomes,
            yes_price=yes_price,
            no_price=no_price,
            volume=float(raw["volume"]) if raw.get("volume") else None,
            liquidity=float(raw["liquidity"]) if raw.get("liquidity") else None,
            end_date=raw.get("endDate"),
            raw=raw,
        )
```

- [ ] **Step 6: Run tests to verify they pass**

```bash
uv run pytest tests/test_polymarket_client.py -v
```

Expected: `3 passed`

- [ ] **Step 7: Commit**

```bash
git add src/predmarket_bot/clients/ tests/test_polymarket_client.py tests/fixtures/polymarket_markets.json
git commit -m "feat(clients): add Polymarket Gamma API client with pagination + retry"
```

---

### Task 6: Kalshi Client

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/clients/kalshi.py`
- Create: `C:/Eric/predmarket-bot/tests/fixtures/kalshi_markets.json`
- Create: `C:/Eric/predmarket-bot/tests/test_kalshi_client.py`

- [ ] **Step 1: Create Kalshi fixture**

Create `tests/fixtures/kalshi_markets.json`:
```json
{
  "markets": [
    {
      "ticker": "BTCPRICE-26JUL",
      "event_ticker": "BTCPRICE",
      "title": "Will Bitcoin close above $100,000 on Jul 31, 2026?",
      "subtitle": "BTC closing price per coinbase",
      "yes_ask": 65,
      "yes_bid": 63,
      "no_ask": 37,
      "no_bid": 35,
      "volume": 15000,
      "open_interest": 8500,
      "close_time": "2026-07-31T20:00:00Z",
      "category": "CRYPTO",
      "status": "open"
    },
    {
      "ticker": "TRUMP2028",
      "event_ticker": "PRES2028",
      "title": "Will Trump win 2028 US Presidential Election?",
      "subtitle": "",
      "yes_ask": 36,
      "yes_bid": 34,
      "no_ask": 66,
      "no_bid": 64,
      "volume": 80000,
      "open_interest": 45000,
      "close_time": "2028-11-06T00:00:00Z",
      "category": "POL",
      "status": "open"
    }
  ],
  "cursor": ""
}
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_kalshi_client.py`:
```python
import json
from pathlib import Path

import httpx
import pytest
import respx

from predmarket_bot.clients.kalshi import KalshiClient, KalshiMarket


@pytest.fixture
def sample_response(fixtures_dir: Path) -> dict:
    return json.loads((fixtures_dir / "kalshi_markets.json").read_text())


@respx.mock
async def test_fetch_open_markets_parses(sample_response):
    respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )
    client = KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
    )
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert len(markets) == 2
    m = markets[0]
    assert isinstance(m, KalshiMarket)
    assert m.external_id == "BTCPRICE-26JUL"
    assert m.title == "Will Bitcoin close above $100,000 on Jul 31, 2026?"
    assert m.yes_ask == 0.65  # cents → decimal
    assert m.yes_bid == 0.63
    assert m.category == "CRYPTO"


@respx.mock
async def test_fetch_retries_on_401_then_succeeds(sample_response):
    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        side_effect=[
            httpx.Response(401),
            httpx.Response(200, json=sample_response),
        ]
    )
    client = KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
    )
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert route.call_count == 2
    assert len(markets) == 2


@respx.mock
async def test_fetch_paginates_via_cursor():
    page1 = {"markets": [_make_market("M1")], "cursor": "next-cursor"}
    page2 = {"markets": [_make_market("M2")], "cursor": ""}

    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        side_effect=[
            httpx.Response(200, json=page1),
            httpx.Response(200, json=page2),
        ]
    )
    client = KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
    )
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert route.call_count == 2
    assert [m.external_id for m in markets] == ["M1", "M2"]


def _make_market(ticker: str) -> dict:
    return {
        "ticker": ticker,
        "event_ticker": "EV",
        "title": f"Question for {ticker}",
        "subtitle": "",
        "yes_ask": 50,
        "yes_bid": 48,
        "no_ask": 52,
        "no_bid": 50,
        "volume": 100,
        "open_interest": 50,
        "close_time": "2027-01-01T00:00:00Z",
        "category": "TEST",
        "status": "open",
    }
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_kalshi_client.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 4: Implement Kalshi client**

Create `src/predmarket_bot/clients/kalshi.py`:
```python
import asyncio
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

log = structlog.get_logger()

MAX_RETRIES = 3
RETRY_BACKOFF_S = [2, 4, 8]


@dataclass
class KalshiMarket:
    external_id: str
    event_ticker: str
    title: str
    subtitle: str | None
    category: str | None
    yes_ask: float | None
    yes_bid: float | None
    no_ask: float | None
    no_bid: float | None
    volume: float | None
    open_interest: float | None
    end_date: str | None
    raw: dict[str, Any]


class KalshiClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={
                "User-Agent": "predmarket-bot/0.1",
                "Authorization": f"Bearer {api_key}",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_open_markets(self) -> list[KalshiMarket]:
        results: list[KalshiMarket] = []
        cursor = ""
        while True:
            page = await self._fetch_page(cursor)
            for raw in page.get("markets", []):
                try:
                    results.append(self._parse(raw))
                except (KeyError, ValueError, TypeError) as e:
                    log.warning("kalshi_parse_skip", ticker=raw.get("ticker"), error=str(e))
            cursor = page.get("cursor", "")
            if not cursor:
                break
        return results

    async def _fetch_page(self, cursor: str) -> dict[str, Any]:
        params: dict[str, str] = {"status": "open", "limit": "1000"}
        if cursor:
            params["cursor"] = cursor

        for attempt in range(MAX_RETRIES):
            try:
                resp = await self._client.get("/markets", params=params)
                if resp.status_code == 401:
                    if attempt == MAX_RETRIES - 1:
                        resp.raise_for_status()
                    await asyncio.sleep(RETRY_BACKOFF_S[attempt])
                    continue
                if resp.status_code >= 500:
                    if attempt == MAX_RETRIES - 1:
                        resp.raise_for_status()
                    await asyncio.sleep(RETRY_BACKOFF_S[attempt])
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError:
                if attempt == MAX_RETRIES - 1:
                    raise
                await asyncio.sleep(RETRY_BACKOFF_S[attempt])
        return {"markets": [], "cursor": ""}

    @staticmethod
    def _parse(raw: dict[str, Any]) -> KalshiMarket:
        def _cents_to_decimal(v: Any) -> float | None:
            if v is None:
                return None
            return float(v) / 100.0

        return KalshiMarket(
            external_id=raw["ticker"],
            event_ticker=raw.get("event_ticker", ""),
            title=raw["title"],
            subtitle=raw.get("subtitle") or None,
            category=raw.get("category"),
            yes_ask=_cents_to_decimal(raw.get("yes_ask")),
            yes_bid=_cents_to_decimal(raw.get("yes_bid")),
            no_ask=_cents_to_decimal(raw.get("no_ask")),
            no_bid=_cents_to_decimal(raw.get("no_bid")),
            volume=float(raw["volume"]) if raw.get("volume") is not None else None,
            open_interest=float(raw["open_interest"]) if raw.get("open_interest") is not None else None,
            end_date=raw.get("close_time"),
            raw=raw,
        )
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_kalshi_client.py -v
```

Expected: `3 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/clients/kalshi.py tests/test_kalshi_client.py tests/fixtures/kalshi_markets.json
git commit -m "feat(clients): add Kalshi API client with cursor pagination + auth retry"
```

---

### Task 7: Claude Client with Budget Tracking

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/clients/claude.py`
- Create: `C:/Eric/predmarket-bot/tests/test_claude_client.py`
- Create: `C:/Eric/predmarket-bot/tests/fixtures/claude_match_response.json`

- [ ] **Step 1: Create Claude response fixture**

Create `tests/fixtures/claude_match_response.json`:
```json
{
  "results": [
    {
      "pair_index": 0,
      "classification": "match",
      "confidence": 0.92,
      "similarities": ["Both ask about Bitcoin hitting $100k", "Same timeframe (mid-2026)"],
      "differences": ["Polymarket uses exact date, Kalshi uses end-of-month"],
      "reasoning": "Strong semantic match on event + timeframe, minor resolution-criteria drift"
    },
    {
      "pair_index": 1,
      "classification": "no_match",
      "confidence": 0.88,
      "similarities": ["Both political"],
      "differences": ["Different candidates, different years"],
      "reasoning": "Unrelated political events"
    }
  ]
}
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_claude_client.py`:
```python
from unittest.mock import AsyncMock, MagicMock

import pytest

from predmarket_bot.clients.claude import (
    BudgetExceededError,
    BudgetTracker,
    ClaudeMatcherClient,
    MatchResult,
)


def test_budget_tracker_allows_under_cap():
    t = BudgetTracker(daily_cap_usd=2.0, monthly_cap_usd=50.0)
    t.record_usage(1000, 500, model="claude-sonnet-4-6")
    # Sonnet: ~$0.003 input, ~$0.0075 output = ~$0.011 total, far under cap
    assert t.spent_today() < 2.0


def test_budget_tracker_blocks_over_daily_cap():
    t = BudgetTracker(daily_cap_usd=0.01, monthly_cap_usd=50.0)
    with pytest.raises(BudgetExceededError, match="daily"):
        t.check_or_raise(estimated_input=100_000, estimated_output=100_000, model="claude-sonnet-4-6")


def test_budget_tracker_monthly_cap():
    t = BudgetTracker(daily_cap_usd=50.0, monthly_cap_usd=0.01)
    with pytest.raises(BudgetExceededError, match="monthly"):
        t.check_or_raise(estimated_input=100_000, estimated_output=100_000, model="claude-sonnet-4-6")


async def test_evaluate_pairs_returns_parsed_results(monkeypatch):
    fake_response = MagicMock()
    fake_response.content = [MagicMock(type="text", text='{"results":[{"pair_index":0,"classification":"match","confidence":0.9,"similarities":["a"],"differences":["b"],"reasoning":"r"}]}')]
    fake_response.usage = MagicMock(input_tokens=1000, output_tokens=500, cache_creation_input_tokens=0, cache_read_input_tokens=0)

    fake_anthropic = MagicMock()
    fake_anthropic.messages.create = AsyncMock(return_value=fake_response)

    client = ClaudeMatcherClient(
        api_key="test",
        model="claude-sonnet-4-6",
        budget=BudgetTracker(daily_cap_usd=10, monthly_cap_usd=100),
    )
    client._anthropic = fake_anthropic

    pairs = [("PM Title A", "Kalshi Title B", {"pm_meta": 1}, {"ks_meta": 2})]
    results = await client.evaluate_pairs(pairs)

    assert len(results) == 1
    assert isinstance(results[0], MatchResult)
    assert results[0].classification == "match"
    assert results[0].confidence == 0.9
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_claude_client.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 4: Implement Claude client**

Create `src/predmarket_bot/clients/claude.py`:
```python
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from anthropic import AsyncAnthropic

log = structlog.get_logger()

MODEL_PRICING_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-4-7": (15.0, 75.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
}

SYSTEM_PROMPT = """You are a prediction-market analyst. Your task is to determine whether pairs of
prediction markets from Polymarket and Kalshi refer to the **same underlying event** with the
**same resolution criteria**.

For each pair, return:
- classification: "match" | "no_match" | "uncertain"
- confidence: 0.0-1.0
- similarities: array of 2-3 concrete commonalities
- differences: array of 2-3 concrete differences
- reasoning: 1-2 sentences

Scoring rubric:
- 0.9+: Same event, same resolution criteria, same timeframe (identical or near-identical)
- 0.7-0.9: Same event, minor resolution-criteria drift, same timeframe
- 0.5-0.7: Related events but different resolution criteria OR different timeframes
- <0.5: Different events or unclear

Return ONLY a valid JSON object matching this schema:
{
  "results": [
    {
      "pair_index": <int>,
      "classification": "<match|no_match|uncertain>",
      "confidence": <float>,
      "similarities": [<string>, ...],
      "differences": [<string>, ...],
      "reasoning": "<string>"
    }
  ]
}
"""


class BudgetExceededError(Exception):
    pass


@dataclass
class MatchResult:
    pair_index: int
    classification: str
    confidence: float
    similarities: list[str]
    differences: list[str]
    reasoning: str


@dataclass
class UsageRecord:
    timestamp: datetime
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    model: str
    cost_usd: float


@dataclass
class BudgetTracker:
    daily_cap_usd: float
    monthly_cap_usd: float
    usage_history: list[UsageRecord] = field(default_factory=list)

    @staticmethod
    def _compute_cost(
        input_tokens: int,
        output_tokens: int,
        cache_read_tokens: int,
        cache_write_tokens: int,
        model: str,
    ) -> float:
        in_price, out_price = MODEL_PRICING_USD_PER_MTOK.get(model, (3.0, 15.0))
        regular_input = input_tokens - cache_read_tokens - cache_write_tokens
        cache_write_cost = cache_write_tokens * in_price * 1.25 / 1_000_000
        cache_read_cost = cache_read_tokens * in_price * 0.10 / 1_000_000
        input_cost = regular_input * in_price / 1_000_000
        output_cost = output_tokens * out_price / 1_000_000
        return input_cost + cache_write_cost + cache_read_cost + output_cost

    def record_usage(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
    ) -> float:
        cost = self._compute_cost(
            input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, model
        )
        self.usage_history.append(
            UsageRecord(
                timestamp=datetime.now(UTC),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_read_tokens=cache_read_tokens,
                cache_write_tokens=cache_write_tokens,
                model=model,
                cost_usd=cost,
            )
        )
        return cost

    def spent_today(self) -> float:
        today = datetime.now(UTC).date()
        return sum(u.cost_usd for u in self.usage_history if u.timestamp.date() == today)

    def spent_this_month(self) -> float:
        now = datetime.now(UTC)
        return sum(
            u.cost_usd
            for u in self.usage_history
            if u.timestamp.year == now.year and u.timestamp.month == now.month
        )

    def check_or_raise(
        self, estimated_input: int, estimated_output: int, model: str
    ) -> None:
        est = self._compute_cost(estimated_input, estimated_output, 0, 0, model)
        if self.spent_today() + est > self.daily_cap_usd:
            raise BudgetExceededError(
                f"daily cap would be exceeded (est {est:.4f}, today {self.spent_today():.4f}, cap {self.daily_cap_usd})"
            )
        if self.spent_this_month() + est > self.monthly_cap_usd:
            raise BudgetExceededError(
                f"monthly cap would be exceeded (est {est:.4f}, month {self.spent_this_month():.4f}, cap {self.monthly_cap_usd})"
            )


class ClaudeMatcherClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        budget: BudgetTracker,
    ):
        self._api_key = api_key
        self._model = model
        self._budget = budget
        self._anthropic = AsyncAnthropic(api_key=api_key)

    async def evaluate_pairs(
        self, pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]]
    ) -> list[MatchResult]:
        if not pairs:
            return []

        user_content = self._build_user_content(pairs)
        est_input = len(SYSTEM_PROMPT) // 4 + len(user_content) // 4
        est_output = len(pairs) * 150
        self._budget.check_or_raise(est_input, est_output, self._model)

        response = await self._anthropic.messages.create(
            model=self._model,
            max_tokens=min(8000, len(pairs) * 300),
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_content}],
        )

        cost = self._budget.record_usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cache_read_tokens=getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
            model=self._model,
        )
        log.info(
            "claude_matcher_call",
            pairs=len(pairs),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=round(cost, 5),
        )

        text = next((b.text for b in response.content if b.type == "text"), "")
        return self._parse_response(text)

    @staticmethod
    def _build_user_content(
        pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
    ) -> str:
        lines = [f"Evaluate these {len(pairs)} market pairs:\n"]
        for i, (pm_title, ks_title, pm_meta, ks_meta) in enumerate(pairs):
            lines.append(f"--- Pair {i} ---")
            lines.append(f"Polymarket: {pm_title}")
            lines.append(f"  category={pm_meta.get('category')}, end_date={pm_meta.get('end_date')}")
            lines.append(f"Kalshi: {ks_title}")
            lines.append(f"  category={ks_meta.get('category')}, end_date={ks_meta.get('end_date')}")
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _parse_response(text: str) -> list[MatchResult]:
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(l for l in lines if not l.startswith("```"))
        data = json.loads(text)
        return [
            MatchResult(
                pair_index=r["pair_index"],
                classification=r["classification"],
                confidence=float(r["confidence"]),
                similarities=r.get("similarities", []),
                differences=r.get("differences", []),
                reasoning=r.get("reasoning", ""),
            )
            for r in data["results"]
        ]
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_claude_client.py -v
```

Expected: `4 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/clients/claude.py tests/test_claude_client.py tests/fixtures/claude_match_response.json
git commit -m "feat(clients): add Claude matcher client with prompt caching + budget tracker"
```

---

## Part C: Collector Jobs

### Task 8: Polymarket Collector Job

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/collector/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/collector/polymarket_job.py`
- Create: `C:/Eric/predmarket-bot/tests/test_polymarket_job.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_polymarket_job.py`:
```python
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.polymarket import PolymarketMarket
from predmarket_bot.collector.polymarket_job import run_polymarket_collector
from predmarket_bot.db.session import get_engine, init_db


@pytest.fixture
def db_engine(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    return engine


async def test_collector_upserts_markets_and_appends_snapshots(db_engine):
    market = PolymarketMarket(
        external_id="0xabc",
        title="Will BTC hit 100k?",
        slug="btc-100k",
        category="crypto",
        outcomes=["Yes", "No"],
        yes_price=0.62,
        no_price=0.38,
        volume=12345.0,
        liquidity=5000.0,
        end_date="2026-06-30T23:59:59Z",
        raw={"id": "0xabc"},
    )
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [market]

    await run_polymarket_collector(mock_client, db_engine)
    await run_polymarket_collector(mock_client, db_engine)  # second run

    with db_engine.connect() as conn:
        markets = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshots = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()
        category = conn.execute(
            text("SELECT category FROM markets WHERE id=:id"),
            {"id": "polymarket:0xabc"},
        ).scalar()

    assert markets == 1
    assert snapshots == 2
    assert category == "crypto"


async def test_collector_tolerates_individual_market_errors(db_engine):
    good = PolymarketMarket(
        external_id="ok",
        title="Good",
        slug="good",
        category="x",
        outcomes=["Yes", "No"],
        yes_price=0.5,
        no_price=0.5,
        volume=0,
        liquidity=0,
        end_date=None,
        raw={},
    )
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [good]

    # Should not raise, should write the good market
    await run_polymarket_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
    assert count == 1
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_polymarket_job.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Create `collector/__init__.py`** (empty file)

- [ ] **Step 4: Implement collector job**

Create `src/predmarket_bot/collector/polymarket_job.py`:
```python
import json
from datetime import UTC, datetime

import structlog
from sqlalchemy import Engine, text

from predmarket_bot.clients.polymarket import PolymarketClient, PolymarketMarket

log = structlog.get_logger()


async def run_polymarket_collector(client: PolymarketClient, engine: Engine) -> None:
    started = datetime.now(UTC)
    try:
        markets = await client.fetch_open_markets()
    except Exception as e:
        log.error("polymarket_collector_fetch_failed", error=str(e))
        raise

    written = 0
    errors = 0
    for m in markets:
        try:
            _upsert_market(engine, m)
            _append_snapshot(engine, m, started)
            written += 1
        except Exception as e:
            log.warning("polymarket_collector_skip", market=m.external_id, error=str(e))
            errors += 1

    duration = (datetime.now(UTC) - started).total_seconds()
    log.info(
        "polymarket_collector_done",
        fetched=len(markets),
        written=written,
        errors=errors,
        duration_s=round(duration, 2),
    )


def _upsert_market(engine: Engine, m: PolymarketMarket) -> None:
    now = datetime.now(UTC)
    market_id = f"polymarket:{m.external_id}"
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO markets (id, platform, external_id, title, subtitle, category,
                                     outcomes, end_date, raw, first_seen_at, last_seen_at, is_closed)
                VALUES (:id, 'polymarket', :ext, :title, :slug, :category, :outcomes,
                        :end_date, :raw, :now, :now, FALSE)
                ON CONFLICT(platform, external_id) DO UPDATE SET
                    title = excluded.title,
                    subtitle = excluded.subtitle,
                    category = excluded.category,
                    outcomes = excluded.outcomes,
                    end_date = excluded.end_date,
                    raw = excluded.raw,
                    last_seen_at = excluded.last_seen_at
                """
            ),
            {
                "id": market_id,
                "ext": m.external_id,
                "title": m.title,
                "slug": m.slug,
                "category": m.category,
                "outcomes": json.dumps(m.outcomes),
                "end_date": m.end_date,
                "raw": json.dumps(m.raw),
                "now": now,
            },
        )


def _append_snapshot(engine: Engine, m: PolymarketMarket, captured_at: datetime) -> None:
    market_id = f"polymarket:{m.external_id}"
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO market_snapshots
                    (market_id, captured_at, yes_price, no_price, volume, liquidity)
                VALUES (:id, :ts, :yes, :no, :vol, :liq)
                """
            ),
            {
                "id": market_id,
                "ts": captured_at,
                "yes": m.yes_price,
                "no": m.no_price,
                "vol": m.volume,
                "liq": m.liquidity,
            },
        )
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_polymarket_job.py -v
```

Expected: `2 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/collector/ tests/test_polymarket_job.py
git commit -m "feat(collector): add Polymarket collector with upsert + snapshot append"
```

---

### Task 9: Kalshi Collector Job

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/collector/kalshi_job.py`
- Create: `C:/Eric/predmarket-bot/tests/test_kalshi_job.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_kalshi_job.py`:
```python
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.kalshi import KalshiMarket
from predmarket_bot.collector.kalshi_job import run_kalshi_collector
from predmarket_bot.db.session import get_engine, init_db


@pytest.fixture
def db_engine(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = get_engine(str(db_path))
    init_db(engine)
    return engine


async def test_kalshi_collector_upserts_and_snapshots(db_engine):
    market = KalshiMarket(
        external_id="BTCPRICE-26JUL",
        event_ticker="BTCPRICE",
        title="Will BTC close above 100k Jul 2026?",
        subtitle="per coinbase",
        category="CRYPTO",
        yes_ask=0.65,
        yes_bid=0.63,
        no_ask=0.37,
        no_bid=0.35,
        volume=15000,
        open_interest=8500,
        end_date="2026-07-31T20:00:00Z",
        raw={"ticker": "BTCPRICE-26JUL"},
    )
    mock_client = AsyncMock()
    mock_client.fetch_open_markets.return_value = [market]

    await run_kalshi_collector(mock_client, db_engine)

    with db_engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, platform, title, category FROM markets")
        ).fetchone()
        snap = conn.execute(
            text("SELECT yes_bid, yes_ask, open_interest FROM market_snapshots")
        ).fetchone()

    assert row == ("kalshi:BTCPRICE-26JUL", "kalshi", market.title, "CRYPTO")
    assert snap.yes_bid == 0.63
    assert snap.yes_ask == 0.65
    assert snap.open_interest == 8500
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_kalshi_job.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement Kalshi collector**

Create `src/predmarket_bot/collector/kalshi_job.py`:
```python
import json
from datetime import UTC, datetime

import structlog
from sqlalchemy import Engine, text

from predmarket_bot.clients.kalshi import KalshiClient, KalshiMarket

log = structlog.get_logger()


async def run_kalshi_collector(client: KalshiClient, engine: Engine) -> None:
    started = datetime.now(UTC)
    try:
        markets = await client.fetch_open_markets()
    except Exception as e:
        log.error("kalshi_collector_fetch_failed", error=str(e))
        raise

    written = 0
    errors = 0
    for m in markets:
        try:
            _upsert_market(engine, m)
            _append_snapshot(engine, m, started)
            written += 1
        except Exception as e:
            log.warning("kalshi_collector_skip", market=m.external_id, error=str(e))
            errors += 1

    duration = (datetime.now(UTC) - started).total_seconds()
    log.info(
        "kalshi_collector_done",
        fetched=len(markets),
        written=written,
        errors=errors,
        duration_s=round(duration, 2),
    )


def _upsert_market(engine: Engine, m: KalshiMarket) -> None:
    now = datetime.now(UTC)
    market_id = f"kalshi:{m.external_id}"
    outcomes = ["Yes", "No"]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO markets (id, platform, external_id, title, subtitle, category,
                                     outcomes, end_date, raw, first_seen_at, last_seen_at, is_closed)
                VALUES (:id, 'kalshi', :ext, :title, :sub, :category, :outcomes,
                        :end_date, :raw, :now, :now, FALSE)
                ON CONFLICT(platform, external_id) DO UPDATE SET
                    title = excluded.title,
                    subtitle = excluded.subtitle,
                    category = excluded.category,
                    outcomes = excluded.outcomes,
                    end_date = excluded.end_date,
                    raw = excluded.raw,
                    last_seen_at = excluded.last_seen_at
                """
            ),
            {
                "id": market_id,
                "ext": m.external_id,
                "title": m.title,
                "sub": m.subtitle,
                "category": m.category,
                "outcomes": json.dumps(outcomes),
                "end_date": m.end_date,
                "raw": json.dumps(m.raw),
                "now": now,
            },
        )


def _append_snapshot(engine: Engine, m: KalshiMarket, captured_at: datetime) -> None:
    market_id = f"kalshi:{m.external_id}"
    yes_price = (
        (m.yes_bid + m.yes_ask) / 2 if m.yes_bid is not None and m.yes_ask is not None else None
    )
    no_price = (
        (m.no_bid + m.no_ask) / 2 if m.no_bid is not None and m.no_ask is not None else None
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO market_snapshots
                    (market_id, captured_at, yes_price, no_price, yes_bid, yes_ask,
                     volume, open_interest)
                VALUES (:id, :ts, :yes, :no, :yb, :ya, :vol, :oi)
                """
            ),
            {
                "id": market_id,
                "ts": captured_at,
                "yes": yes_price,
                "no": no_price,
                "yb": m.yes_bid,
                "ya": m.yes_ask,
                "vol": m.volume,
                "oi": m.open_interest,
            },
        )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/test_kalshi_job.py -v
```

Expected: `1 passed`

- [ ] **Step 5: Commit**

```bash
git add src/predmarket_bot/collector/kalshi_job.py tests/test_kalshi_job.py
git commit -m "feat(collector): add Kalshi collector with upsert + snapshot"
```

---

## Part D: Matcher

### Task 10: Pre-Filter

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/matcher/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/matcher/pre_filter.py`
- Create: `C:/Eric/predmarket-bot/tests/test_pre_filter.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_pre_filter.py`:
```python
from datetime import datetime, timedelta, UTC

from predmarket_bot.matcher.pre_filter import (
    CATEGORY_MAPPING,
    MarketRef,
    extract_keywords,
    find_candidate_pairs,
    map_category,
)


def test_extract_keywords_removes_stopwords_lowercase():
    result = extract_keywords("Will Bitcoin reach $100k by 2026?")
    assert "bitcoin" in result
    assert "100k" in result or "2026" in result
    assert "will" not in result
    assert "by" not in result


def test_extract_keywords_handles_punctuation():
    result = extract_keywords("Trump wins 2028 election?!")
    assert "trump" in result
    assert "2028" in result
    assert "election" in result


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
            end_date=datetime(2026, 7, 31, tzinfo=UTC),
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
            end_date=datetime(2026, 7, 15, tzinfo=UTC),
        ),
    ]
    pairs = find_candidate_pairs(pm, ks, excluded_pairs={("polymarket:1", "kalshi:A")})
    assert pairs == []
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_pre_filter.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Create `matcher/__init__.py`** (empty file)

- [ ] **Step 4: Implement pre-filter**

Create `src/predmarket_bot/matcher/pre_filter.py`:
```python
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

DATE_WINDOW = timedelta(days=14)

CATEGORY_MAPPING: dict[str, dict[str, str]] = {
    "kalshi": {
        "POL": "politics",
        "POLITICS": "politics",
        "CRYPTO": "crypto",
        "ECON": "economics",
        "FINANCE": "economics",
        "CLIMATE": "climate",
        "WEATHER": "climate",
        "WORLD": "world",
        "SPORTS": "sports",
        "ENTERTAINMENT": "entertainment",
        "TECH": "tech",
        "SCIENCE": "science",
    },
    "polymarket": {
        "politics": "politics",
        "crypto": "crypto",
        "economics": "economics",
        "climate": "climate",
        "world": "world",
        "sports": "sports",
        "entertainment": "entertainment",
        "tech": "tech",
        "science": "science",
    },
}

STOPWORDS = frozenset({
    "a", "an", "the", "will", "be", "by", "on", "at", "in", "of", "to", "for",
    "and", "or", "but", "is", "are", "was", "were", "does", "did", "do", "this",
    "that", "it", "as", "with", "from", "than", "then", "so", "if", "when",
    "what", "which", "who", "whom", "how", "why", "any", "some", "all",
})

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def extract_keywords(title: str) -> set[str]:
    tokens = _TOKEN_RE.findall(title.lower())
    return {t for t in tokens if t not in STOPWORDS and len(t) >= 2}


def map_category(raw: str | None, platform: str) -> str | None:
    if not raw:
        return None
    return CATEGORY_MAPPING.get(platform, {}).get(raw) or CATEGORY_MAPPING.get(platform, {}).get(raw.upper()) or CATEGORY_MAPPING.get(platform, {}).get(raw.lower())


@dataclass(frozen=True)
class MarketRef:
    id: str
    title: str
    category: str | None
    end_date: datetime | None


def find_candidate_pairs(
    polymarket_markets: list[MarketRef],
    kalshi_markets: list[MarketRef],
    excluded_pairs: set[tuple[str, str]],
) -> list[tuple[MarketRef, MarketRef]]:
    results: list[tuple[MarketRef, MarketRef]] = []

    pm_prepped = [
        (m, map_category(m.category, "polymarket"), extract_keywords(m.title))
        for m in polymarket_markets
    ]
    ks_prepped = [
        (m, map_category(m.category, "kalshi"), extract_keywords(m.title))
        for m in kalshi_markets
    ]

    for pm, pm_cat, pm_kw in pm_prepped:
        if not pm_cat or not pm.end_date:
            continue
        for ks, ks_cat, ks_kw in ks_prepped:
            if not ks_cat or not ks.end_date:
                continue
            if pm_cat != ks_cat:
                continue
            if abs((pm.end_date - ks.end_date).total_seconds()) > DATE_WINDOW.total_seconds():
                continue
            if not (pm_kw & ks_kw):
                continue
            if (pm.id, ks.id) in excluded_pairs:
                continue
            results.append((pm, ks))

    return results
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_pre_filter.py -v
```

Expected: `7 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/matcher/ tests/test_pre_filter.py
git commit -m "feat(matcher): add deterministic pre-filter for candidate pairs"
```

---

### Task 11: Matcher Prompt Snapshot Test

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/matcher/prompt.py`
- Create: `C:/Eric/predmarket-bot/tests/test_matcher_prompt.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_matcher_prompt.py`:
```python
from predmarket_bot.matcher.prompt import build_user_content


def test_build_user_content_contains_all_pairs():
    pairs = [
        ("Will BTC hit 100k?", "BTC 100k Jul 2026",
         {"category": "crypto", "end_date": "2026-06-30"},
         {"category": "CRYPTO", "end_date": "2026-07-31"}),
        ("Trump 2028?", "Trump wins presidency 2028",
         {"category": "politics", "end_date": "2028-11-05"},
         {"category": "POL", "end_date": "2028-11-06"}),
    ]
    content = build_user_content(pairs)

    assert "Pair 0" in content
    assert "Pair 1" in content
    assert "Will BTC hit 100k?" in content
    assert "Trump wins presidency 2028" in content
    assert "crypto" in content
    assert "2028-11-05" in content


def test_build_user_content_empty_pairs():
    assert "0 market pairs" in build_user_content([])
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_matcher_prompt.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement prompt module**

Create `src/predmarket_bot/matcher/prompt.py`:
```python
from typing import Any


def build_user_content(
    pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
) -> str:
    lines = [f"Evaluate these {len(pairs)} market pairs:\n"]
    for i, (pm_title, ks_title, pm_meta, ks_meta) in enumerate(pairs):
        lines.append(f"--- Pair {i} ---")
        lines.append(f"Polymarket: {pm_title}")
        lines.append(f"  category={pm_meta.get('category')}, end_date={pm_meta.get('end_date')}")
        lines.append(f"Kalshi: {ks_title}")
        lines.append(f"  category={ks_meta.get('category')}, end_date={ks_meta.get('end_date')}")
        lines.append("")
    return "\n".join(lines)
```

Also update `claude.py` to use this shared module:

In `src/predmarket_bot/clients/claude.py`, replace the `_build_user_content` staticmethod body with a call to the shared module:
```python
from predmarket_bot.matcher.prompt import build_user_content

# Inside class ClaudeMatcherClient:
@staticmethod
def _build_user_content(
    pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
) -> str:
    return build_user_content(pairs)
```

- [ ] **Step 4: Run all tests to verify nothing broke**

```bash
uv run pytest -v
```

Expected: all previous tests still pass, 2 new pass.

- [ ] **Step 5: Commit**

```bash
git add src/predmarket_bot/matcher/prompt.py src/predmarket_bot/clients/claude.py tests/test_matcher_prompt.py
git commit -m "refactor(matcher): extract prompt building to shared module"
```

---

### Task 12: Matcher Job Orchestration

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/matcher/job.py`
- Create: `C:/Eric/predmarket-bot/tests/test_matcher_job.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_matcher_job.py`:
```python
import json
from datetime import datetime, UTC
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.claude import MatchResult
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
                """INSERT INTO markets (id, platform, external_id, title, category, outcomes, end_date, raw, is_closed)
                VALUES
                ('polymarket:PM1', 'polymarket', 'PM1', 'Will BTC hit 100k?', 'crypto', '["Yes","No"]', '2026-06-30T23:59:59Z', '{}', 0),
                ('kalshi:KS1', 'kalshi', 'KS1', 'BTC closes above 100k Jul 2026', 'CRYPTO', '["Yes","No"]', '2026-07-15T23:59:59Z', '{}', 0),
                ('kalshi:KS2', 'kalshi', 'KS2', 'Unrelated sports market', 'SPORTS', '["Yes","No"]', '2026-07-10T23:59:59Z', '{}', 0)
                """
            )
        )
    return engine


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
            text("SELECT polymarket_id, kalshi_id, classification, confidence FROM match_candidates")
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


async def test_matcher_skips_already_classified(seeded_db):
    with seeded_db.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO match_candidates (polymarket_id, kalshi_id, classification, confidence, model)
                VALUES ('polymarket:PM1', 'kalshi:KS1', 'no_match', 0.85, 'claude-sonnet-4-6')"""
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


async def test_matcher_handles_batch_error_and_continues(seeded_db):
    with seeded_db.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO markets (id, platform, external_id, title, category, outcomes, end_date, raw, is_closed)
                VALUES
                ('polymarket:PM2', 'polymarket', 'PM2', 'Trump 2028?', 'politics', '["Yes","No"]', '2028-11-05T23:59:59Z', '{}', 0),
                ('kalshi:KS3', 'kalshi', 'KS3', 'Trump wins presidency 2028', 'POL', '["Yes","No"]', '2028-11-06T23:59:59Z', '{}', 0)"""
            )
        )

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
        count = conn.execute(text("SELECT COUNT(*) FROM match_candidates")).scalar()
    assert count == 1
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_matcher_job.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement matcher job**

Create `src/predmarket_bot/matcher/job.py`:
```python
import json
from dataclasses import asdict
from datetime import datetime, UTC
from typing import Any

import structlog
from sqlalchemy import Engine, text

from predmarket_bot.clients.claude import BudgetExceededError, ClaudeMatcherClient, MatchResult
from predmarket_bot.matcher.pre_filter import MarketRef, find_candidate_pairs

log = structlog.get_logger()


async def run_matcher(
    engine: Engine,
    claude: ClaudeMatcherClient,
    batch_size: int,
    confidence_threshold: float,
    model: str,
) -> None:
    started = datetime.now(UTC)

    pm_markets = _load_open_markets(engine, "polymarket")
    ks_markets = _load_open_markets(engine, "kalshi")
    excluded = _load_excluded_pairs(engine)

    candidate_pairs = find_candidate_pairs(pm_markets, ks_markets, excluded)

    log.info(
        "matcher_pre_filter_done",
        polymarket=len(pm_markets),
        kalshi=len(ks_markets),
        excluded=len(excluded),
        candidates=len(candidate_pairs),
    )

    if not candidate_pairs:
        log.info("matcher_nothing_to_do")
        return

    market_meta = _load_market_meta(engine)
    written = 0
    matches = 0
    batch_errors = 0
    budget_stopped = False

    for batch_start in range(0, len(candidate_pairs), batch_size):
        batch = candidate_pairs[batch_start : batch_start + batch_size]
        evaluate_input = [
            (
                pm.title,
                ks.title,
                market_meta.get(pm.id, {}),
                market_meta.get(ks.id, {}),
            )
            for pm, ks in batch
        ]
        try:
            results = await claude.evaluate_pairs(evaluate_input)
        except BudgetExceededError as e:
            log.warning("matcher_budget_cap_reached", error=str(e), processed_batches=batch_start // batch_size)
            budget_stopped = True
            break
        except Exception as e:
            log.error("matcher_batch_error", error=str(e), batch_start=batch_start)
            batch_errors += 1
            continue

        for r in results:
            if r.pair_index >= len(batch):
                log.warning("matcher_invalid_pair_index", idx=r.pair_index)
                continue
            pm, ks = batch[r.pair_index]
            candidate_id = _insert_candidate(engine, pm.id, ks.id, r, model)
            if candidate_id is not None:
                written += 1
                if r.classification == "match" and r.confidence >= confidence_threshold:
                    _insert_opportunity(engine, candidate_id)
                    matches += 1

    duration = (datetime.now(UTC) - started).total_seconds()
    log.info(
        "matcher_done",
        candidates_evaluated=written,
        matches=matches,
        batch_errors=batch_errors,
        budget_stopped=budget_stopped,
        duration_s=round(duration, 2),
    )


def _load_open_markets(engine: Engine, platform: str) -> list[MarketRef]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """SELECT id, title, category, end_date FROM markets
                WHERE platform = :p AND is_closed = 0 AND end_date IS NOT NULL"""
            ),
            {"p": platform},
        ).fetchall()
    return [
        MarketRef(
            id=r.id,
            title=r.title,
            category=r.category,
            end_date=_parse_ts(r.end_date),
        )
        for r in rows
    ]


def _parse_ts(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=UTC)
    try:
        s = str(val).replace("Z", "+00:00")
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _load_excluded_pairs(engine: Engine) -> set[tuple[str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT polymarket_id, kalshi_id FROM match_candidates")
        ).fetchall()
    return {(r.polymarket_id, r.kalshi_id) for r in rows}


def _load_market_meta(engine: Engine) -> dict[str, dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, category, end_date FROM markets")).fetchall()
    return {r.id: {"category": r.category, "end_date": r.end_date} for r in rows}


def _insert_candidate(
    engine: Engine, pm_id: str, ks_id: str, r: MatchResult, model: str
) -> int | None:
    reasoning_payload = json.dumps(
        {
            "reasoning": r.reasoning,
            "similarities": r.similarities,
            "differences": r.differences,
        }
    )
    try:
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    """INSERT INTO match_candidates
                    (polymarket_id, kalshi_id, classification, confidence, reasoning, model)
                    VALUES (:pm, :ks, :cls, :conf, :reason, :model)"""
                ),
                {
                    "pm": pm_id,
                    "ks": ks_id,
                    "cls": r.classification,
                    "conf": r.confidence,
                    "reason": reasoning_payload,
                    "model": model,
                },
            )
            return int(result.lastrowid) if result.lastrowid else None
    except Exception as e:
        log.warning("matcher_insert_candidate_failed", pm=pm_id, ks=ks_id, error=str(e))
        return None


def _insert_opportunity(engine: Engine, candidate_id: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT OR IGNORE INTO opportunities (candidate_id) VALUES (:cid)"""
            ),
            {"cid": candidate_id},
        )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/test_matcher_job.py -v
```

Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add src/predmarket_bot/matcher/job.py tests/test_matcher_job.py
git commit -m "feat(matcher): add matcher orchestration with batching + error recovery"
```

---

## Part E: Analyzer

### Task 13: Spread + Fees Calculations

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/analyzer/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/analyzer/spread.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/analyzer/fees.py`
- Create: `C:/Eric/predmarket-bot/tests/test_spread.py`
- Create: `C:/Eric/predmarket-bot/tests/test_fees.py`

- [ ] **Step 1: Write failing test for spread**

Create `tests/test_spread.py`:
```python
from datetime import datetime, UTC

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
```

- [ ] **Step 2: Write failing test for fees**

Create `tests/test_fees.py`:
```python
from predmarket_bot.analyzer.fees import (
    KALSHI_PER_CONTRACT_FEE_USD,
    POLYMARKET_TAKER_FEE_PCT,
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
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_spread.py tests/test_fees.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 4: Implement analyzer modules**

Create `src/predmarket_bot/analyzer/__init__.py` (empty).

Create `src/predmarket_bot/analyzer/spread.py`:
```python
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
    """Returns (peak_spread_pct, peak_at). Aligns snapshots by nearest timestamp within drift tolerance."""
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
```

Create `src/predmarket_bot/analyzer/fees.py`:
```python
POLYMARKET_TAKER_FEE_PCT = 2.0
KALSHI_PER_CONTRACT_FEE_USD = 0.07


def is_profitable_after_fees(
    spread_pct: float,
    position_usd: float,
) -> bool:
    """Rough break-even check for a 2-legged cross-venue arbitrage position.

    Assumes ~$1 per contract pricing on Kalshi, Polymarket charged proportionally.
    """
    gross_profit_usd = position_usd * spread_pct / 100.0
    polymarket_fee = position_usd * POLYMARKET_TAKER_FEE_PCT / 100.0
    approx_contracts = position_usd  # Kalshi contracts priced ~$0.01-$1, take upper-bound estimate
    kalshi_fee = approx_contracts * KALSHI_PER_CONTRACT_FEE_USD
    total_fees = polymarket_fee + kalshi_fee
    return gross_profit_usd > total_fees
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_spread.py tests/test_fees.py -v
```

Expected: `6 passed`

- [ ] **Step 6: Commit**

```bash
git add src/predmarket_bot/analyzer/ tests/test_spread.py tests/test_fees.py
git commit -m "feat(analyzer): add spread computation + fee calculator"
```

---

### Task 14: Analyzer Notebook

**Files:**
- Create: `C:/Eric/predmarket-bot/notebooks/opportunity_report.py`

- [ ] **Step 1: Create analyzer notebook (marimo script)**

Create `notebooks/opportunity_report.py`:
```python
"""Phase 0 Opportunity Report — run manually after 2-3 weeks of data collection.

Usage:
    uv run --extra analysis marimo edit notebooks/opportunity_report.py

Or as plain script:
    uv run --extra analysis python notebooks/opportunity_report.py
"""

import json
import os
import sys
from datetime import datetime, UTC
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from predmarket_bot.analyzer.spread import SnapshotPoint, compute_peak_spread
from predmarket_bot.analyzer.fees import is_profitable_after_fees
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
            rows.append({
                "candidate_id": row.id,
                "pm_title": row.pm_title[:60],
                "ks_title": row.ks_title[:60],
                "confidence": row.confidence,
                "peak_spread_pct": round(peak_pct, 2),
                "profitable": profitable,
                "peak_at": peak_at,
            })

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
    print(f"\nRECOMMENDATION: {'Proceed to Phase 1' if all_passed else 'Review strategy before Phase 1'}")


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
```

- [ ] **Step 2: Commit**

```bash
git add notebooks/opportunity_report.py
git commit -m "feat(analyzer): add phase 0 opportunity report script"
```

---

## Part F: Main App + Maintenance Jobs

### Task 15: Maintenance Jobs (mark_closed, heartbeat, integrity)

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/jobs/__init__.py`
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/jobs/maintenance.py`
- Create: `C:/Eric/predmarket-bot/tests/test_maintenance_jobs.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_maintenance_jobs.py`:
```python
from datetime import datetime, timedelta, UTC
from pathlib import Path

import pytest
from sqlalchemy import text

from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.jobs.maintenance import (
    check_integrity,
    heartbeat,
    mark_closed_markets,
)


@pytest.fixture
def db_engine(tmp_path: Path):
    engine = get_engine(str(tmp_path / "t.db"))
    init_db(engine)
    return engine


def test_mark_closed_flags_past_end_date(db_engine):
    past = datetime.now(UTC) - timedelta(days=1)
    future = datetime.now(UTC) + timedelta(days=5)
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO markets (id, platform, external_id, title, outcomes, end_date, raw, is_closed)
                VALUES
                ('polymarket:A', 'polymarket', 'A', 'old', '[]', :past, '{}', 0),
                ('polymarket:B', 'polymarket', 'B', 'new', '[]', :future, '{}', 0)"""
            ),
            {"past": past, "future": future},
        )

    updated = mark_closed_markets(db_engine)
    assert updated == 1

    with db_engine.connect() as conn:
        closed = conn.execute(
            text("SELECT is_closed FROM markets WHERE id=:id"), {"id": "polymarket:A"}
        ).scalar()
        open_ = conn.execute(
            text("SELECT is_closed FROM markets WHERE id=:id"), {"id": "polymarket:B"}
        ).scalar()
    assert closed == 1
    assert open_ == 0


def test_heartbeat_logs_alive(caplog):
    heartbeat()


def test_check_integrity_ok(db_engine):
    result = check_integrity(db_engine)
    assert result is True
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_maintenance_jobs.py -v
```

Expected: `ModuleNotFoundError`

- [ ] **Step 3: Implement maintenance jobs**

Create `src/predmarket_bot/jobs/__init__.py` (empty).

Create `src/predmarket_bot/jobs/maintenance.py`:
```python
from datetime import datetime, UTC

import structlog
from sqlalchemy import Engine, text

log = structlog.get_logger()


def mark_closed_markets(engine: Engine) -> int:
    now = datetime.now(UTC)
    with engine.begin() as conn:
        result = conn.execute(
            text(
                """UPDATE markets SET is_closed = 1
                WHERE is_closed = 0 AND end_date IS NOT NULL AND end_date < :now"""
            ),
            {"now": now},
        )
    log.info("mark_closed_done", updated=result.rowcount)
    return result.rowcount


def heartbeat() -> None:
    log.info("heartbeat", ts=datetime.now(UTC).isoformat())


def check_integrity(engine: Engine) -> bool:
    with engine.connect() as conn:
        result = conn.execute(text("PRAGMA integrity_check")).scalar()
    ok = result == "ok"
    if ok:
        log.info("integrity_check_ok")
    else:
        log.error("integrity_check_failed", result=result)
    return ok
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/test_maintenance_jobs.py -v
```

Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add src/predmarket_bot/jobs/ tests/test_maintenance_jobs.py
git commit -m "feat(jobs): add maintenance jobs (mark_closed, heartbeat, integrity)"
```

---

### Task 16: Main Entry Point + Scheduler

**Files:**
- Create: `C:/Eric/predmarket-bot/src/predmarket_bot/main.py`

- [ ] **Step 1: Create main module**

Create `src/predmarket_bot/main.py`:
```python
import asyncio
import signal
from contextlib import AsyncExitStack

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from predmarket_bot.clients.claude import BudgetTracker, ClaudeMatcherClient
from predmarket_bot.clients.kalshi import KalshiClient
from predmarket_bot.clients.polymarket import PolymarketClient
from predmarket_bot.collector.kalshi_job import run_kalshi_collector
from predmarket_bot.collector.polymarket_job import run_polymarket_collector
from predmarket_bot.config import Settings
from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.jobs.maintenance import check_integrity, heartbeat, mark_closed_markets
from predmarket_bot.logging_setup import configure_logging
from predmarket_bot.matcher.job import run_matcher

log = structlog.get_logger()


async def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    log.info("bot_starting", version="0.1.0", db=settings.db_path)

    engine = get_engine(settings.db_path)
    init_db(engine)

    async with AsyncExitStack() as stack:
        pm_client = PolymarketClient(settings.polymarket_base_url)
        ks_client = KalshiClient(settings.kalshi_base_url, settings.kalshi_api_key)
        stack.push_async_callback(pm_client.aclose)
        stack.push_async_callback(ks_client.aclose)

        budget = BudgetTracker(
            daily_cap_usd=settings.claude_daily_usd_cap,
            monthly_cap_usd=settings.claude_monthly_usd_cap,
        )
        claude = ClaudeMatcherClient(
            api_key=settings.anthropic_api_key,
            model=settings.claude_model,
            budget=budget,
        )

        scheduler = AsyncIOScheduler(timezone="UTC")
        scheduler.add_job(
            run_polymarket_collector, CronTrigger(minute=3),
            args=[pm_client, engine], id="pm_collector", max_instances=1, coalesce=True,
        )
        scheduler.add_job(
            run_kalshi_collector, CronTrigger(minute=7),
            args=[ks_client, engine], id="ks_collector", max_instances=1, coalesce=True,
        )
        scheduler.add_job(
            mark_closed_markets, CronTrigger(minute=0),
            args=[engine], id="mark_closed", max_instances=1, coalesce=True,
        )
        scheduler.add_job(
            heartbeat, CronTrigger(minute="*/15"),
            id="heartbeat", max_instances=1, coalesce=True,
        )
        scheduler.add_job(
            check_integrity, CronTrigger(hour=3, minute=15),
            args=[engine], id="integrity_check", max_instances=1,
        )
        scheduler.add_job(
            run_matcher, CronTrigger(hour=4, minute=30),
            args=[engine, claude, settings.matcher_batch_size,
                  settings.matcher_confidence_threshold, settings.claude_model],
            id="matcher", max_instances=1, coalesce=True,
        )

        scheduler.start()
        log.info("scheduler_started", jobs=[j.id for j in scheduler.get_jobs()])

        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        def _shutdown(sig: int) -> None:
            log.info("shutdown_signal_received", signal=sig)
            stop_event.set()

        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, _shutdown, sig)
            except NotImplementedError:
                signal.signal(sig, lambda s, _f: _shutdown(s))

        await stop_event.wait()

        log.info("scheduler_shutting_down")
        scheduler.shutdown(wait=True)
        log.info("bot_stopped")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Smoke test locally**

```bash
cd C:/Eric/predmarket-bot
cp .env.example .env
# Edit .env: set ANTHROPIC_API_KEY and KALSHI_API_KEY to real test values
# Set DB_PATH=./data/predmarket.db
mkdir -p ./data
timeout 10 uv run python -m predmarket_bot.main || echo "stopped"
```

Expected: logs show `bot_starting`, `scheduler_started`, at least one `heartbeat` entry, then clean shutdown.

- [ ] **Step 3: Commit**

```bash
git add src/predmarket_bot/main.py
git commit -m "feat(main): add entry point with APScheduler + graceful shutdown"
```

---

### Task 17: E2E Pipeline Test

**Files:**
- Create: `C:/Eric/predmarket-bot/tests/test_pipeline_e2e.py`

- [ ] **Step 1: Write E2E test**

Create `tests/test_pipeline_e2e.py`:
```python
import json
from datetime import datetime, UTC
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from predmarket_bot.clients.claude import MatchResult
from predmarket_bot.clients.kalshi import KalshiMarket
from predmarket_bot.clients.polymarket import PolymarketMarket
from predmarket_bot.collector.kalshi_job import run_kalshi_collector
from predmarket_bot.collector.polymarket_job import run_polymarket_collector
from predmarket_bot.db.session import get_engine, init_db
from predmarket_bot.jobs.maintenance import mark_closed_markets
from predmarket_bot.matcher.job import run_matcher


async def test_full_pipeline_with_mocked_clients(tmp_path: Path):
    engine = get_engine(str(tmp_path / "e2e.db"))
    init_db(engine)

    pm_mock = AsyncMock()
    pm_mock.fetch_open_markets.return_value = [
        PolymarketMarket(
            external_id="pm_btc",
            title="Will Bitcoin hit 100k by June 2026?",
            slug="btc-100k",
            category="crypto",
            outcomes=["Yes", "No"],
            yes_price=0.62,
            no_price=0.38,
            volume=10000,
            liquidity=5000,
            end_date="2026-06-30T23:59:59Z",
            raw={"id": "pm_btc"},
        )
    ]

    ks_mock = AsyncMock()
    ks_mock.fetch_open_markets.return_value = [
        KalshiMarket(
            external_id="ks_btc",
            event_ticker="BTCPRICE",
            title="Bitcoin above 100k Jul 2026",
            subtitle="",
            category="CRYPTO",
            yes_ask=0.65,
            yes_bid=0.63,
            no_ask=0.37,
            no_bid=0.35,
            volume=15000,
            open_interest=8000,
            end_date="2026-07-15T23:59:59Z",
            raw={"ticker": "ks_btc"},
        )
    ]

    await run_polymarket_collector(pm_mock, engine)
    await run_kalshi_collector(ks_mock, engine)
    mark_closed_markets(engine)

    claude_mock = AsyncMock()
    claude_mock.evaluate_pairs.return_value = [
        MatchResult(
            pair_index=0,
            classification="match",
            confidence=0.92,
            similarities=["Both ask about Bitcoin 100k in mid-2026"],
            differences=["Different exact end dates"],
            reasoning="Same event, same timeframe",
        )
    ]
    await run_matcher(engine, claude_mock, 30, 0.8, "claude-sonnet-4-6")

    with engine.connect() as conn:
        opportunities = conn.execute(text("SELECT COUNT(*) FROM opportunities")).scalar()
        candidates = conn.execute(text("SELECT COUNT(*) FROM match_candidates")).scalar()
        markets = conn.execute(text("SELECT COUNT(*) FROM markets")).scalar()
        snapshots = conn.execute(text("SELECT COUNT(*) FROM market_snapshots")).scalar()

    assert markets == 2
    assert snapshots == 2
    assert candidates == 1
    assert opportunities == 1
```

- [ ] **Step 2: Run E2E**

```bash
uv run pytest tests/test_pipeline_e2e.py -v
```

Expected: `1 passed`

- [ ] **Step 3: Run full test suite**

```bash
uv run pytest -v
```

Expected: all tests pass.

- [ ] **Step 4: Commit**

```bash
git add tests/test_pipeline_e2e.py
git commit -m "test: add end-to-end pipeline integration test"
```

---

## Part G: Deployment

### Task 18: Dockerfile + .dockerignore

**Files:**
- Create: `C:/Eric/predmarket-bot/Dockerfile`
- Create: `C:/Eric/predmarket-bot/.dockerignore`

- [ ] **Step 1: Create `.dockerignore`**

```
.git/
.github/
.gitea/
.venv/
venv/
__pycache__/
*.pyc
.pytest_cache/
.mypy_cache/
.ruff_cache/
.env
*.db
*.db-wal
*.db-shm
/data/
/backup/
notebooks/
docs/
tests/
*.md
.vscode/
.idea/
```

- [ ] **Step 2: Create `Dockerfile`**

```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
RUN pip install --no-cache-dir uv==0.4.20
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ ./src/
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
WORKDIR /app
RUN useradd -r -u 1000 -m appuser && mkdir -p /data && chown appuser:appuser /data
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
COPY --chown=appuser:appuser src/ ./src/
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src
USER appuser
VOLUME /data
CMD ["python", "-m", "predmarket_bot.main"]
```

- [ ] **Step 3: Build locally**

```bash
cd C:/Eric/predmarket-bot
docker build -t predmarket-bot:dev .
```

Expected: build succeeds.

- [ ] **Step 4: Smoke test container**

```bash
docker run --rm \
  -e ANTHROPIC_API_KEY=sk-ant-test \
  -e KALSHI_API_KEY=test-key \
  -e DB_PATH=/data/predmarket.db \
  -v $(pwd)/data:/data \
  --name predmarket-smoke \
  -d predmarket-bot:dev

sleep 5
docker logs predmarket-smoke
docker stop predmarket-smoke
```

Expected: logs show `bot_starting`, `scheduler_started`, at least one `heartbeat`.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile .dockerignore
git commit -m "chore(docker): add multi-stage Dockerfile + dockerignore"
```

---

### Task 19: docker-compose + CI Workflow

**Files:**
- Create: `C:/Eric/predmarket-bot/docker-compose.yml`
- Create: `C:/Eric/predmarket-bot/.gitea/workflows/ci.yml`

- [ ] **Step 1: Create `docker-compose.yml` (local dev)**

```yaml
services:
  bot:
    build: .
    container_name: predmarket-bot
    restart: unless-stopped
    env_file: .env
    volumes:
      - ./data:/data
    environment:
      DB_PATH: /data/predmarket.db
      LOG_LEVEL: DEBUG
```

- [ ] **Step 2: Create GitHub Actions CI workflow**

Create `.github/workflows/ci.yml`:
```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install uv
        run: pip install uv==0.4.20

      - name: Sync dependencies
        run: uv sync --all-extras --frozen

      - name: Lint
        run: uv run ruff check .

      - name: Format check
        run: uv run ruff format --check .

      - name: Type check
        run: uv run mypy src/

      - name: Run tests
        run: uv run pytest -v

  docker-build:
    runs-on: ubuntu-latest
    needs: test
    steps:
      - uses: actions/checkout@v4
      - name: Build image
        run: docker build -t predmarket-bot:ci .
```

- [ ] **Step 3: Verify lint + format + type locally**

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/
uv run pytest -v
```

If any failures: fix them before proceeding.

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml .github/workflows/ci.yml
git commit -m "chore(ci): add github actions CI workflow + docker-compose for local dev"
```

---

### Task 20: Deployment Docs + Final README

**Files:**
- Modify: `C:/Eric/predmarket-bot/README.md`
- Create: `C:/Eric/predmarket-bot/DEPLOYMENT.md`

- [ ] **Step 1: Write comprehensive README**

Replace `README.md` with:
```markdown
# predmarket-bot — Phase 0

Prediction Market Arbitrage Opportunity Research Bot.

Tracks Polymarket + Kalshi markets hourly, uses Claude once daily to identify
semantically equivalent market pairs, and records price-spread opportunities.

**Status:** Phase 0 (research, no trading).

## Docs

- Spec: `../docs/superpowers/specs/2026-04-19-predmarket-bot-phase0-design.md`
- Plan: `../docs/superpowers/plans/2026-04-19-predmarket-bot-phase0.md`
- Deployment: `DEPLOYMENT.md`

## Quick Start (Local Dev)

```bash
# Install uv: https://github.com/astral-sh/uv
uv sync --all-extras

# Config
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY and KALSHI_API_KEY

mkdir -p ./data
export DB_PATH=./data/predmarket.db

# Run tests
uv run pytest -v

# Run bot locally
uv run python -m predmarket_bot.main
```

## Architecture

Single Python container, three internal modules:
- `collector/` — hourly fetch of Polymarket + Kalshi markets
- `matcher/` — daily Claude-based semantic matching (Sonnet 4.6)
- `analyzer/` — post-hoc analysis notebook

SQLite persistent volume, APScheduler in-process, httpx async, pydantic-settings config.

## Run Analysis

After 2-3 weeks of data collection:
```bash
uv run --extra analysis python notebooks/opportunity_report.py
```

## Exit Criteria (Phase 0 → Phase 1)

Proceed to Phase 1 (paper trading) if:
- ≥ 10 opportunities recorded
- ≥ 5 profitable after fees
- ≥ 1 with peak spread > 3% and duration > 6h

See spec for full criteria.
```

- [ ] **Step 2: Create DEPLOYMENT.md**

```markdown
# Deployment

## Coolify (Production)

1. **GitHub Repo:** `github.com/Ericson-TM/predmarket-bot` (main branch, public).

2. **Coolify Application:**
   - New Application → Git Source → select `predmarket-bot` repo
   - Build Pack: Dockerfile
   - Port: none (no HTTP)

3. **Environment Variables** (via Coolify UI):
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   KALSHI_API_KEY=...
   CLAUDE_MODEL=claude-sonnet-4-6
   CLAUDE_DAILY_USD_CAP=2.00
   CLAUDE_MONTHLY_USD_CAP=50.00
   DB_PATH=/data/predmarket.db
   LOG_LEVEL=INFO
   ```

4. **Persistent Volume:**
   - Source: `predmarket_data`
   - Target: `/data`
   - Mode: rw

5. **Deploy** → monitor logs for `bot_starting` + `scheduler_started`.

## Backups

Coolify cronjob (daily 05:00 UTC):
```bash
docker exec predmarket-bot \
  sqlite3 /data/predmarket.db \
  ".backup /data/backup-$(date +%Y%m%d).db"
```

Retain 7 days, rotate manually or via second cronjob.

## Secrets Rotation

- **Anthropic API key:** regenerate in Anthropic console → update Coolify env → redeploy
- **Kalshi API key:** read-only permission; regenerate in Kalshi account → update → redeploy

## Monitoring

### Daily Check (5 min)
- Coolify → Logs → grep for `heartbeat` within last hour
- Check for recent `ERROR` level entries

### Weekly Check (30 min, Sunday)
- `SELECT COUNT(*) FROM match_candidates WHERE evaluated_at > datetime('now', '-7 days')`
- Spot-check 3-5 random matches for false positives
- Run `notebooks/opportunity_report.py` — trend check

## Incident Playbook

**"Bot silent for >24h":** Coolify logs → SIGKILL/OOM? → Redeploy.

**"Claude costs exploding":** grep logs for `budget_cap_reached` → check `match_candidates` count/day → lower `CLAUDE_DAILY_USD_CAP`.

**"No opportunities in N days":** query `markets` (collector running?) → query `match_candidates` (matcher running?) → review matcher batch size + confidence threshold.

## Rolling Back

```bash
# In Coolify UI → Application → Deployments → pick earlier deployment → Redeploy
```

SQLite migrations are forward-only additive; no rollback issue for Phase 0.
```

- [ ] **Step 3: Final test suite run**

```bash
cd C:/Eric/predmarket-bot
uv run ruff check .
uv run ruff format --check .
uv run mypy src/
uv run pytest -v
```

All must pass.

- [ ] **Step 4: Commit**

```bash
git add README.md DEPLOYMENT.md
git commit -m "docs: add deployment guide + expand README"
```

- [ ] **Step 5: Push to GitHub (public repo at `Ericson-TM`)**

Create the repo first via `gh` CLI (requires `gh auth login` once):
```bash
cd C:/Eric/predmarket-bot
gh repo create Ericson-TM/predmarket-bot --public --source=. --remote=origin --description "Prediction market arbitrage opportunity research bot (Phase 0)"
git push -u origin main
```

- [ ] **Step 6: Coolify deployment — LATER (skip for now)**

Coolify deployment is deferred until the build is complete and user has approved. When ready, follow `DEPLOYMENT.md`.

---

## Post-Deployment

**Day 1-2:** Watch logs closely. Verify:
- Both collectors fire at :03 and :07
- No repeated warnings
- SQLite file grows in `/data`

**Day 3:** Verify matcher ran at 04:30 UTC. Inspect `match_candidates` count.

**Week 1:** First spot-check of matches. Tune matcher prompt if precision < 70%.

**Week 2-3:** Data accumulates. Run analyzer notebook weekly.

**End of Week 3:** Exit-criteria evaluation. Decide Phase 1 / strategy revision / abort.

---

## Plan Self-Review Notes

This plan covers all spec sections:
- §3 Architecture → Tasks 1, 15-18
- §4 Components → Tasks 5-14
- §5 Data Model → Task 4
- §6 Scheduling → Task 16
- §7 Error-Handling → covered in every task (retries, logging, tolerance)
- §8 Testing → every task includes TDD + Task 17 E2E
- §9 Deployment → Tasks 18-20
- §10 Operations → Task 20 docs
- §11 Exit Criteria → Task 14 analyzer
