import json
from pathlib import Path

import httpx
import pytest
import respx

from predmarket_bot.clients.polymarket import PolymarketClient, PolymarketMarket


@pytest.fixture
def sample_response(fixtures_dir: Path) -> list[dict]:
    return json.loads((fixtures_dir / "polymarket_markets.json").read_text())


@pytest.mark.asyncio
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
    client = PolymarketClient(base_url="https://gamma-api.polymarket.com")
    markets = await client.fetch_open_markets()
    await client.aclose()

    assert route.call_count == 3
    assert markets == []


@pytest.mark.asyncio
@respx.mock
async def test_fetch_raises_after_max_retries():
    respx.get("https://gamma-api.polymarket.com/markets").mock(
        return_value=httpx.Response(503)
    )
    client = PolymarketClient(base_url="https://gamma-api.polymarket.com")
    with pytest.raises(httpx.HTTPStatusError):
        await client.fetch_open_markets()
    await client.aclose()
