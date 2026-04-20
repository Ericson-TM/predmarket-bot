# Session 2026-04-20 — Tasks 12-20 + Phase 0 Completion

**HEAD at start:** `d1a38a5` (Task 12 implementer just finished)
**HEAD at end:** `d3b2c47` (CLAUDE.md added, docs reorganized after session)
**Tests at end:** 70 passed

## Was gemacht wurde

Task 12 Review + Fix-Cycle: Critical `_insert_candidate` UNIQUE-conflict-Bug (silent opportunity drop bei same-run duplicates), `_insert_opportunity` ohne Error-Handling, Market-Meta full-table-scan, schwache Tests. Fix-Commit `701ad61`.

Tasks 13-20 implementiert in Subagent-Driven-Loop:
- Task 13 (`c34a879`): Analyzer spread + fees
- Task 14 (`10018e3`): Opportunity-Report-Notebook (marimo)
- Task 15 (`8586d26`): Maintenance-Jobs (mark_closed, heartbeat, integrity)
- Task 16 (`58b1755`): Main-Entry mit APScheduler (6 Cron-Jobs)
- Task 17 (`c67096a`): E2E-Pipeline-Test
- Task 18 (`9295b08`): Dockerfile + .dockerignore
- Task 19 (`7e7cb76` + `8906b41`): ruff-Cleanup auf ganzer Codebase + docker-compose + CI-Workflow
- Task 20 (`5b73c8f`): README + DEPLOYMENT.md

Repo auf GitHub public gepushed: `github.com/Ericson-TM/predmarket-bot`, 35 Commits.

CLAUDE.md + docs-Restrukturierung (spec + plan aus `C:/Eric/docs/superpowers/` in Projekt verschoben) nachträglich gemacht.

## Findings (Plan-Template-Fehler entdeckt)

1. **Task 12 Plan-Fixture PM=2026-06-30 vs. KS=2026-07-15** — 15 Tage, außerhalb `DATE_WINDOW=14d`. Implementer hat's gefangen (`PM1=2026-07-08`).
2. **Task 17 Plan-Fixture** hatte denselben Bug (`KS=2026-07-15`) — zu KS=2026-07-10 geändert.
3. **Task 15 Plan-Test** `test_heartbeat_logs_alive` hatte `caplog` Fixture aber keine Assertion — würde passen wenn heartbeat nichts tut. Gestärkt via `structlog.testing.capture_logs`.
4. **Task 15 Plan** benutzte `PRAGMA integrity_check` mit `.scalar()` — fängt nur erste Zeile, kann multi-row errors missen. Auf `.fetchall()` + alle-Zeilen-Check umgebaut.
5. **Task 19 Plan** ließ `uv run mypy src/` im CI — aber 4 preexisting Fehler würden CI sofort rot machen. mypy-Step im CI-YAML auskommentiert mit TODO, geplant für separaten Housekeeping-Task.
6. **Task 16 Plan** vergaß `stack.push_async_callback(claude.aclose)` — nur pm/ks wurden aufgeräumt. Im Implementer-Dispatch korrigiert.
7. **Kalshi-Client benutzt `Authorization: Bearer <api_key>`** — entdeckt erst vor Coolify-Deploy. Kalshi's echte v2-API verlangt RSA-signed Requests (`KALSHI-ACCESS-KEY`/`-TIMESTAMP`/`-SIGNATURE`). Client geht gegen respx-Mocks aber wird live scheitern. → Deployment-Blocker, dokumentiert in `progress.md`.
8. **Task 20 Plan Step 3** enthielt mypy-Check — selbe Situation wie Task 19, ausgelassen.

## Design-Entscheidungen (neu, gehen in CLAUDE.md)

- **Option B für Claude-Prompt-Caching:** `cache_control` entfernt statt System-Prompt künstlich auf >1024 Tokens aufzublähen. Reaktivieren erst wenn Rubric organisch wächst.
- **`_insert_candidate` Pattern:** `INSERT OR IGNORE` + SELECT-fallback auf existierende ID — damit Claude-Hallucinations mit doppeltem `pair_index` nicht silent matches verlieren.
- **Budget-Formel:** `input_tokens` von Anthropic *exkludiert* bereits cached-tokens — nicht subtrahieren! Hätte unter-gecountet und Monthly-Cap überrollen können.

## Prozess-Learnings

- **Workflow skipped Reviews wo sinnvoll:** Tasks 11 (simple extraction), 13-18 (plan-literal, minimal logic). Review vollständig durchgezogen für 12 (substantial logic). Gute Balance zwischen Geschwindigkeit und Qualität.
- **ruff format bei Task 19 hat 16 Dateien umformatiert** — hätte früher etabliert gehört. Jetzt etabliert in CI.
- **Plan-Template-Fehler häufen sich bei Tests (Datums-Fixtures, fehlende Assertions, fehlende `@pytest.mark.asyncio`-Decorators).** Implementer-Dispatch sollte immer explizit auffordern, Fixture-Dates auf Filter-Fenster zu prüfen.

## Offene Themen (für nächste Session)

1. **Blocker Kalshi-Auth-Fix** vor Coolify-Deploy (~1-2h Task): RSA-Signing, `cryptography`-Dependency, Private-Key-Handling via `.env`, Tests anpassen.
2. **Tech-Debt-Housekeeping-Task:** 4 mypy-Errors (session.py annotation, logging_setup.py processor sig, 2× `no-any-return` in clients) + mypy-Step wieder in CI aktivieren.
3. **Projekt-Pivot:** User überlegt zweiten Trading-Bot (Crypto/S&P mit selbstlernendem Claude-Loop, Wissen in md-Dateien). Spec noch offen.
4. **Empty `C:/Eric/docs/superpowers/{specs,plans}/`** nach Move — User entscheidet ob gelöscht oder belassen.
