# predmarket-bot — Progress Log

**Last updated:** 2026-04-20 (Tag 2)
**Aktueller Stand:** 7 von 20 Tasks (Phase 0). Alle 3 Clients (Polymarket, Kalshi, Claude+Budget) fertig.

## Referenzen

- **Spec:** `C:/Eric/docs/superpowers/specs/2026-04-19-predmarket-bot-phase0-design.md`
- **Plan:** `C:/Eric/docs/superpowers/plans/2026-04-19-predmarket-bot-phase0.md` (20 Tasks)
- **Projekt-Root:** `C:/Eric/predmarket-bot/`
- **Workflow:** Subagent-Driven Development (Plan → Implementer → Spec-Review → Code-Quality-Review → Fix-Cycle pro Task)
- **Modellstrategie:** Opus für Controller/Planung, Sonnet für Implementer/Reviewer

## Fortschritt Übersicht

| Task | Status | Commits | Notizen |
|------|--------|---------|---------|
| 1: Projekt-Bootstrap | ✅ DONE | `f9c67e2`, `8a4e2a3` | uv+pyproject; Fix: uv.lock comitten, ruff/mypy/pytest tighten |
| 2: Config (pydantic-settings) | ✅ DONE | `5783397`, `860735e` | 12 Felder; Fix: Literal log_level, ValidationError, .env.example ergänzt |
| 3: Logging (structlog + secret-strip) | ✅ DONE | `b43e139`, `2b0ca95` | Fix: structlog-reset autouse, mehr SENSITIVE_KEYS (17), shallow-scan comment |
| 4: DB Schema + Session (SQLite WAL) | ✅ DONE | `bbd51db`, `0a5c015` | 4 Tabellen, 5 Indexes; Fix: FK-Test, check_same_thread comment |
| 5: Polymarket Client | ✅ DONE | `3edc508`, `18d7e13` | Fix: Pattern stabilisiert (injected sleep, async ctx mgr, MAX_PAGES, 4xx no-retry) |
| 6: Kalshi Client | ✅ DONE | `b8c0697`, `54b8d0b` | Fix: 401-retry cap auf 1, unreachable fallback raus (auch polymarket.py), raw.get() konsistent, MAX_PAGES-Test |
| 7: Claude Client + Budget | ✅ DONE | `5a58da2`, `53fce14` | Fix: Cost-Formel (Cache-Tokens nicht subtrahieren!), cache_control entfernt (Option B, defer auf Task 11), Retry-Loop für RateLimit/APIConnection, async context manager, defensive JSON parsing |
| 8–20 | pending | — | — |

**Tests:** 29 passed in 1.87s (Stand nach Task 7 Fix-Cycle). Volle Suite bleibt grün nach jedem Task.

**Preexisting Tech Debt (nicht von Task 6 eingeführt, aber dokumentieren):**
- 4 mypy Errors (session.py missing annotation, logging_setup.py processor Signatur, 2x `no-any-return` in Client `_fetch_page` / `_fetch_open_markets`)
- 7 ruff Findings (u.a. unused `io.StringIO` Import in `test_logging.py`). 5 davon `--fix`-bar.
- **Entscheidung:** erst in einem separaten Housekeeping-Task clearen, nicht scope-creep in Feature-Tasks.

## Wichtige Design-Entscheidungen (nicht aus Code ablesbar)

- **`asyncio_mode = "strict"`** (nicht `"auto"`): Plan hatte `auto`, bewusst in Task 1's Fix-Cycle auf `strict` upgegradet. Alle `async def test_*` brauchen `@pytest.mark.asyncio`. Safer als `auto` weil unmarked async tests sichtbar brechen statt silent coroutine zu returnieren.
- **Client-Pattern stabilisiert nach Task 5-Review** (vor Task 6 implementiert):
  - `RETRY_BACKOFF_S = [2, 4]` (nicht `[2,4,8]` — nur 2 Sleeps bei 3 Attempts)
  - `sleep` als Callable injizierbar via Constructor → Tests `_no_sleep` statt 12s Realzeit
  - `__aenter__`/`__aexit__` + Tests nutzen `async with`
  - `MAX_PAGES` Safety-Ceiling mit `for/else` Log-Warning
  - Single `except HTTPStatusError`-Branch statt Duplikat-Check
  - `is not None` für numerische Felder (nicht Falsy-Check — `""` soll skippen, `"0"` soll bleiben)
- **Retry-Policy-Unterschied Polymarket vs. Kalshi:** Polymarket propagiert 4xx sofort. Kalshi retried 401 (transientes Auth-Problem), aber andere 4xx (400/403/404) propagieren. Das ist ein echter Kalshi-Design-Choice, kein Widerspruch.
- **Budget Caps:** `CLAUDE_DAILY_USD_CAP=2.00`, `CLAUDE_MONTHLY_USD_CAP=50.00` (in config.py + .env.example).
- **Modell:** `claude-sonnet-4-6` für Matching-Calls (siehe config.py `claude_model`).

## Offene externe Abhängigkeiten

- [ ] **Kalshi-Account + Read-Only API Key** (User macht nebenbei). Wird erst für Task 20 (Deployment/Live-Collection) gebraucht. Alle Client-/Job-Tasks funktionieren mit `respx`-Mocks.
- [ ] **GitHub-Repo `Ericson-TM/predmarket-bot`** — wird in Task 20 erstellt (`gh repo create --public`).
- [ ] **Coolify-Deployment** — in Task 20 dokumentiert, aber explizit deferred ("eins nach dem anderen" — User-Feedback).
- [ ] **Anthropic API Key für predmarket-bot** — wird ebenfalls erst bei Deployment gebraucht.

## Nächster Schritt (Task 8 starten)

**Task 8: Polymarket Collector Job** (Plan ab Zeile ~1609):
- `src/predmarket_bot/collector/polymarket_job.py`
- Nutzt `PolymarketClient.fetch_active_markets()` → Upsert in `markets` Tabelle + Insert in `market_snapshots`
- Scheduler läuft stündlich (APScheduler wird in Task 16 verdrahtet)
- DB-Session via `db.session.get_engine()`, SQLAlchemy Core für Upsert (`INSERT ... ON CONFLICT DO UPDATE`)
- Error-Handling: einzelner fehlgeschlagener Market-Parse darf nicht den ganzen Collection-Run killen

**Bekannte Plan-Template-Risiken (aus Tasks 5/6/7 Learnings):**
- Strict-async Tests brauchen `@pytest.mark.asyncio`
- Kein `self._api_key` oder sensitive-value-on-self
- Pattern-Fidelity: injected `now()`-Callable für Tests, structured logging, async context manager

## Zukunft: Prompt Caching reaktivieren

In **Task 11** (Matcher Prompt Module) wird der System-Prompt mit vollständiger Rubric + Edge-Case-Beispielen wachsen. Sobald er ≥1024 Tokens ist: `cache_control={"type": "ephemeral"}` wieder auf `system=[...]` setzen (claude.py — aktueller Kommentar über `messages.create` Call erinnert daran). Dead-Code für Cache-Pricing ist bereits drin (`_compute_cost` handhabt cache_read/cache_write additiv korrekt).

## Danach: Tasks 7–20 grobe Roadmap

- **Task 7:** Claude-Client mit Prompt-Caching + Budget-Tracker (tägl./monatl. USD-Caps; refuse-to-call wenn überzogen). Dritter Client, Pattern jetzt etabliert.
- **Task 8–9:** Collector-Jobs (Polymarket + Kalshi) — schreiben in DB, upsert markets + insert market_snapshots.
- **Task 10:** Pre-Filter (deterministic: category/keyword/date) vor dem Claude-Matching.
- **Task 11–12:** Matcher-Prompt-Modul (shared) + Matcher-Job-Orchestration (tägl. 4:30 UTC, Batching, Confidence-Threshold).
- **Task 13–14:** Analyzer (spread + fees) + Notebook `opportunity_report.py` (marimo).
- **Task 15:** Maintenance-Jobs (mark_closed, heartbeat, integrity).
- **Task 16:** Main Entry + APScheduler-Cron.
- **Task 17:** E2E-Pipeline-Test.
- **Task 18–19:** Dockerfile + docker-compose + GitHub Actions CI.
- **Task 20:** Docs + `gh repo create Ericson-TM/predmarket-bot --public`.

## Wichtige Kommandos für morgen

```bash
# In Projekt-Root arbeiten
cd C:/Eric/predmarket-bot

# Alle Tests laufen lassen (Stand heute Abend: 19 passed)
uv run pytest -v

# Ein einzelner Test-File
uv run pytest tests/test_kalshi_client.py -v

# Git-Log seit Anfang
git log --oneline

# Aktuellen HEAD anschauen
git show --stat HEAD
```

## Exit-Kriterien Phase 0 (Entscheidung über Phase 1 in ~1-3 Monaten)

- ≥10 `opportunities` in der DB
- ≥5 davon profitabel nach Fees
- ≥1 Peak-Spread >3 % über ≥6h Dauer

Wenn erreicht → Phase 1 (Paper Trading) planen. Wenn nicht → Phase 0 verlängern oder Konzept verwerfen.
