import json
from pathlib import Path

import httpx
import pytest
import respx

from predmarket_bot.clients.polymarket import PolymarketClient, PolymarketMarket


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
def sample_response(fixtures_dir: Path) -> list[dict]:
    return json.loads((fixtures_dir / "polymarket_markets.json").read_text())


@pytest.mark.asyncio
@respx.mock
async def test_fetch_open_markets_parses_response(sample_response):
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )

    async with PolymarketClient(base_url="https://gamma-api.polymarket.com") as client:
        markets = await client.fetch_open_markets()

    # sample fixture has 3 items but one is malformed (missing "question"); 2 parse successfully
    assert len(markets) == 2
    m = markets[0]
    assert isinstance(m, PolymarketMarket)
    assert m.external_id == "0xabc123"
    assert m.title == "Will Bitcoin hit $100k by 2026-06-30?"
    assert m.yes_price == 0.62
    assert m.no_price == 0.38
    assert m.category == "crypto"


@pytest.mark.asyncio
@respx.mock
async def test_parse_error_is_logged_and_skipped(sample_response):
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )

    async with PolymarketClient(base_url="https://gamma-api.polymarket.com") as client:
        markets = await client.fetch_open_markets()

    # The malformed market (id "0xbad000", missing "question") is skipped, the two good ones parse
    ids = {m.external_id for m in markets}
    assert "0xbad000" not in ids
    assert ids == {"0xabc123", "0xdef456"}


@pytest.mark.asyncio
@respx.mock
async def test_fetch_retries_on_5xx():
    route = respx.get("https://gamma-api.polymarket.com/markets").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, json=[]),
        ]
    )
    async with PolymarketClient(
        base_url="https://gamma-api.polymarket.com", sleep=_no_sleep
    ) as client:
        markets = await client.fetch_open_markets()

    assert route.call_count == 3
    assert markets == []


@pytest.mark.asyncio
@respx.mock
async def test_fetch_raises_after_max_retries():
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(503)
    )
    async with PolymarketClient(
        base_url="https://gamma-api.polymarket.com", sleep=_no_sleep
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.fetch_open_markets()


@pytest.mark.asyncio
@respx.mock
async def test_4xx_does_not_retry():
    route = respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(404)
    )
    async with PolymarketClient(
        base_url="https://gamma-api.polymarket.com", sleep=_no_sleep
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.fetch_open_markets()

    assert route.call_count == 1  # no retries on 4xx
