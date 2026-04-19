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
