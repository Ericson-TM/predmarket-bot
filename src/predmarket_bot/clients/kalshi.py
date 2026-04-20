import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

log = structlog.get_logger()

MAX_RETRIES = 3
RETRY_BACKOFF_S = [2, 4]  # 2 delays = 3 attempts; matches Polymarket client
PAGE_LIMIT = 1000
MAX_PAGES = 100  # safety ceiling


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
    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={
                "User-Agent": "predmarket-bot/0.1",
                "Authorization": f"Bearer {api_key}",
            },
        )
        self._sleep = sleep

    async def __aenter__(self) -> "KalshiClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_open_markets(self) -> list[KalshiMarket]:
        results: list[KalshiMarket] = []
        cursor = ""
        for _ in range(MAX_PAGES):
            page = await self._fetch_page(cursor)
            for raw in page.get("markets", []):
                try:
                    results.append(self._parse(raw))
                except (KeyError, ValueError, TypeError) as e:
                    log.warning("kalshi_parse_skip", ticker=raw.get("ticker"), error=str(e))
            cursor = page.get("cursor") or ""
            if not cursor:
                break
        else:
            log.warning("kalshi_pagination_ceiling_hit", max_pages=MAX_PAGES, markets=len(results))
        return results

    async def _fetch_page(self, cursor: str) -> dict[str, Any]:
        params: dict[str, str] = {"status": "open", "limit": str(PAGE_LIMIT)}
        if cursor:
            params["cursor"] = cursor

        for attempt in range(MAX_RETRIES):
            try:
                resp = await self._client.get("/markets", params=params)
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                is_last = attempt == MAX_RETRIES - 1
                is_401 = status == 401
                is_5xx = 500 <= status < 600

                # Auth-failure: cap at 1 retry (attempt 0 → retry; attempt 1 → raise)
                if is_401 and attempt >= 1:
                    raise
                # Other 4xx: never retry
                if not is_401 and not is_5xx:
                    raise
                # Last attempt on 5xx: raise
                if is_last:
                    raise
                # Otherwise: sleep + retry
                await self._sleep(RETRY_BACKOFF_S[attempt])
        raise RuntimeError("unreachable: retry loop exited without return or raise")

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
            volume=float(v) if (v := raw.get("volume")) is not None else None,
            open_interest=float(oi) if (oi := raw.get("open_interest")) is not None else None,
            end_date=raw.get("close_time"),
            raw=raw,
        )
