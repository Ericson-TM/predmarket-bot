import json
from datetime import UTC, datetime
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
        except BudgetExceededError:
            log.warning(
                "matcher_budget_cap_reached",
                processed_batches=batch_start // batch_size,
            )
            budget_stopped = True
            break
        except Exception:
            # Intentional broad catch: one failing batch must not kill the whole daily run.
            # Errors are logged per-batch with full context; the next batch is still attempted.
            log.error("matcher_batch_error", batch_start=batch_start, exc_info=True)
            batch_errors += 1
            continue

        for r in results:
            if r.pair_index >= len(batch):
                log.warning("matcher_invalid_pair_index", idx=r.pair_index, batch_len=len(batch))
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
    # Excluded pairs = all previously-classified pairs (match/no_match/uncertain).
    # Once Claude has labeled a pair, we trust that label forever; re-evaluation
    # would duplicate spend. If titles/categories change materially, a manual
    # DELETE from match_candidates is needed to trigger re-evaluation.
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT polymarket_id, kalshi_id FROM match_candidates")
        ).fetchall()
    return {(r.polymarket_id, r.kalshi_id) for r in rows}


def _load_market_meta(engine: Engine) -> dict[str, dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, category, end_date FROM markets WHERE is_closed = 0")
        ).fetchall()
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
                    """INSERT OR IGNORE INTO match_candidates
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
            if result.lastrowid:
                return int(result.lastrowid)
            # Row already existed — fetch its id so the opportunity can still be linked
            row = conn.execute(
                text(
                    "SELECT id FROM match_candidates"
                    " WHERE polymarket_id = :pm AND kalshi_id = :ks"
                ),
                {"pm": pm_id, "ks": ks_id},
            ).fetchone()
            return int(row.id) if row else None
    except Exception:
        log.warning("matcher_insert_candidate_failed", pm=pm_id, ks=ks_id, exc_info=True)
        return None


def _insert_opportunity(engine: Engine, candidate_id: int) -> None:
    # INSERT OR IGNORE: opportunities.candidate_id has a UNIQUE constraint, so if a
    # prior run already created the opportunity row, we silently skip rather than error.
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT OR IGNORE INTO opportunities (candidate_id) VALUES (:cid)"),
                {"cid": candidate_id},
            )
    except Exception:
        log.warning("matcher_insert_opportunity_failed", cid=candidate_id, exc_info=True)
