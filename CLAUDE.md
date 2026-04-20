# predmarket-bot — Agent Context

Prediction-Market-Arbitrage-Research-Bot (Phase 0 = nur Daten sammeln + Claude-Matching, kein Trading). Read this file and `docs/progress.md` at the start of any session before making changes.

## Status pointer

Aktueller Stand, Task-Status, Commit-SHAs, Blocker und nächster Schritt leben in `docs/progress.md`. Immer zuerst dort schauen — `CLAUDE.md` dokumentiert nur stabile Projekt-Konventionen, `progress.md` ist Ground-Truth für den Fortschritt.

## Ziel & Phasen

Phase 0 validiert, ob Cross-Venue-Arbitrage zwischen Polymarket und Kalshi überhaupt existiert, bevor Phase 1 (Paper Trading) oder Phase 3 (echtes Geld) gebaut wird.

Exit-Kriterien Phase 0:
- ≥ 10 `opportunities` in der DB
- ≥ 5 davon profitabel nach Fees
- ≥ 1 Peak-Spread > 3 % über ≥ 6h Dauer

## Referenzdokumente

- **Spec:** `docs/phase0-spec.md`
- **Plan:** `docs/phase0-plan.md` (20 Tasks)
- **Progress-Log:** `docs/progress.md`
- **Deployment-Playbook:** `DEPLOYMENT.md`
- **Session-Logs:** `docs/sessions/YYYY-MM-DD-*.md` (pro Session geschrieben, s. unten)

## Session Memory (Agent-Kontinuität)

Am Ende jeder Arbeitssession an diesem Projekt schreibt der Agent eine Session-Zusammenfassung nach `docs/sessions/YYYY-MM-DD-<slug>.md` mit:
- Was wurde gemacht (Commits, Entscheidungen, verworfene Ansätze)
- Findings (bugs entdeckt, Plan-Template-Fehler, Design-Erkenntnisse)
- Offene Fragen für die nächste Session

Ziel: Agent lernt über Sessions hinweg aus Findings, nicht nur aus dem Code-Endzustand. Bei Session-Start: neueste Session-Datei lesen bevor gearbeitet wird.

## Workflow-Konventionen

- **Subagent-Driven:** pro Task Implementer → Code-Quality-Review → Fix-Cycle. Nie inline ausführen.
- **Modell-Split:** Opus als Controller (Planung, Review-Dispatching), Sonnet für Subagents (Implementer + Reviewer) — spart Credits.
- **Plan-Review-Execute-Review:** vor jedem Task Plan lesen, danach Code-Review, dann Fix-Cycle falls Findings.

## Design-Entscheidungen (nicht aus Code ableitbar)

### Async / Testing
- `asyncio_mode = "strict"` in `pyproject.toml` — *nicht* `auto` wie im Plan ursprünglich vorgesehen. Grund: unmarked async tests brechen sichtbar statt silent Coroutines zu returnen. Konsequenz: alle `async def test_*` brauchen `@pytest.mark.asyncio`.

### Client-Pattern (nach Task-5-Review stabilisiert)
- `RETRY_BACKOFF_S = [2, 4]` — 2 Sleeps bei 3 Attempts
- `sleep` als Callable injizierbar via Constructor → Tests können mit `_no_sleep` laufen statt 12s Realzeit
- `__aenter__`/`__aexit__` + `aclose()` — immer als `async with` verwenden
- `MAX_PAGES` Safety-Ceiling mit `for/else` Log-Warning gegen endlose Pagination
- `is not None` für numerische Felder (nicht Falsy — `"0"` soll gültig bleiben, `""` soll skippen)

### Retry-Policy (Unterschied Polymarket vs. Kalshi — Absicht, kein Widerspruch)
- Polymarket: 4xx propagiert sofort (kein Retry)
- Kalshi: 401 retried 1× (transientes Auth-Problem), andere 4xx propagieren sofort

### Budget & Modell
- `CLAUDE_DAILY_USD_CAP=2.00`, `CLAUDE_MONTHLY_USD_CAP=50.00`
- Modell: `claude-sonnet-4-6` für Matching
- Budget-Tracker ist **in-memory** (persistente Speicherung = Phase-1-Arbeit)
- Kritisch: in `_compute_cost` nie cache-tokens von `input_tokens` subtrahieren — Anthropic's `response.usage.input_tokens` exkludiert cached tokens bereits, `cache_creation_input_tokens` und `cache_read_input_tokens` sind additiv

### Prompt Caching
- Aktuell deaktiviert — System-Prompt <1024 Tokens (Sonnet-Minimum fürs Caching)
- Reaktivieren wenn Rubric erweitert wird und Prompt ≥1024 Tokens erreicht. Dead-Code für Cache-Pricing ist bereits vorhanden (`_compute_cost` behandelt cache_read/cache_write korrekt additiv).

### Pre-Filter
- `DATE_WINDOW = timedelta(days=14)` — Marktpaar ausgeschlossen wenn `abs(pm.end_date - ks.end_date) > 14 Tage`
- Category-Mapping: Kalshi UPPERCASE → lowercase (Polymarket-Format)
- STOPWORDS als `frozenset` für Performance

### DB-Idempotenz
- `INSERT OR IGNORE` auf UNIQUE constraints (match_candidates, opportunities) — Re-Runs idempotent
- `_insert_candidate` macht `INSERT OR IGNORE` + SELECT-fallback auf existing row, damit same-run-duplicates keine matches silently verlieren

## Bekannte Tech-Debt (deferred, nicht im Feature-Scope)

- 4 mypy Strict-Errors: `session.py` annotation, `logging_setup.py` processor signature, 2× `no-any-return` in clients `_fetch_page` / `_fetch_open_markets`
- mypy-Step in `.github/workflows/ci.yml` ist mit TODO-Comment auskommentiert
- SQLite datetime-DeprecationWarnings (SQLAlchemy-seitig, nicht own code)
- Erst in separatem Housekeeping-Task clearen, nicht scope-creep in Feature-Tasks

## Build / Test Commands

```bash
cd C:/Eric/predmarket-bot
uv sync --all-extras                    # inkl. dev + analysis extras
uv run pytest -v                        # volle Suite (70 Tests, Stand 2026-04-20)
uv run ruff check .                     # Lint (muss clean sein)
uv run ruff format --check .            # Format (muss clean sein)
uv run python -m predmarket_bot.main    # Bot lokal starten (braucht .env)
```

## Deployment

Siehe `DEPLOYMENT.md`. Repo public unter `github.com/Ericson-TM/predmarket-bot`. Coolify pending — aktueller Blocker dokumentiert in `docs/progress.md`.
