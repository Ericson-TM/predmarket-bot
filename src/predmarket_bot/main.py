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
        stack.push_async_callback(claude.aclose)

        scheduler = AsyncIOScheduler(timezone="UTC")
        scheduler.add_job(
            run_polymarket_collector,
            CronTrigger(minute=3),
            args=[pm_client, engine],
            id="pm_collector",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            run_kalshi_collector,
            CronTrigger(minute=7),
            args=[ks_client, engine],
            id="ks_collector",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            mark_closed_markets,
            CronTrigger(minute=0),
            args=[engine],
            id="mark_closed",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            heartbeat,
            CronTrigger(minute="*/15"),
            id="heartbeat",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            check_integrity,
            CronTrigger(hour=3, minute=15),
            args=[engine],
            id="integrity_check",
            max_instances=1,
        )
        scheduler.add_job(
            run_matcher,
            CronTrigger(hour=4, minute=30),
            args=[
                engine,
                claude,
                settings.matcher_batch_size,
                settings.matcher_confidence_threshold,
                settings.claude_model,
            ],
            id="matcher",
            max_instances=1,
            coalesce=True,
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
