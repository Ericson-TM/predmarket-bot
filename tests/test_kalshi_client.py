import json
from pathlib import Path

import httpx
import pytest
import respx

import predmarket_bot.clients.kalshi as kalshi_module
from predmarket_bot.clients.kalshi import KalshiClient, KalshiMarket


async def _no_sleep(_: float) -> None:
    return None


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


@pytest.fixture
def sample_response(fixtures_dir: Path) -> dict:
    return json.loads((fixtures_dir / "kalshi_markets.json").read_text())


@pytest.mark.asyncio
@respx.mock
async def test_fetch_open_markets_parses(sample_response):
    respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
    ) as client:
        markets = await client.fetch_open_markets()

    assert len(markets) == 2
    m = markets[0]
    assert isinstance(m, KalshiMarket)
    assert m.external_id == "BTCPRICE-26JUL"
    assert m.title == "Will Bitcoin close above $100,000 on Jul 31, 2026?"
    assert m.yes_ask == 0.65
    assert m.yes_bid == 0.63
    assert m.category == "CRYPTO"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_retries_on_401_then_succeeds(sample_response):
    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        side_effect=[
            httpx.Response(401),
            httpx.Response(200, json=sample_response),
        ]
    )
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
        sleep=_no_sleep,
    ) as client:
        markets = await client.fetch_open_markets()

    assert route.call_count == 2
    assert len(markets) == 2


@pytest.mark.asyncio
@respx.mock
async def test_fetch_retries_on_5xx_then_succeeds(sample_response):
    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(200, json=sample_response),
        ]
    )
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
        sleep=_no_sleep,
    ) as client:
        markets = await client.fetch_open_markets()

    assert route.call_count == 2
    assert len(markets) == 2


@pytest.mark.asyncio
@respx.mock
async def test_non_401_4xx_does_not_retry():
    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        return_value=httpx.Response(404)
    )
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
        sleep=_no_sleep,
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.fetch_open_markets()

    assert route.call_count == 1  # 404 is permanent, no retry


@pytest.mark.asyncio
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
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
        sleep=_no_sleep,
    ) as client:
        markets = await client.fetch_open_markets()

    assert route.call_count == 2
    assert [m.external_id for m in markets] == ["M1", "M2"]


@pytest.mark.asyncio
@respx.mock
async def test_parse_error_is_logged_and_skipped(sample_response):
    # Add a malformed market inline (missing "title" — required field)
    sample_response["markets"].append(
        {
            "ticker": "BAD-MKT",
            "event_ticker": "BAD",
            # "title" intentionally absent
            "yes_ask": 50,
            "yes_bid": 48,
            "no_ask": 52,
            "no_bid": 50,
            "volume": 10,
            "open_interest": 5,
            "close_time": "2027-01-01T00:00:00Z",
            "category": "TEST",
            "status": "open",
        }
    )
    respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        return_value=httpx.Response(200, json=sample_response)
    )
    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
    ) as client:
        markets = await client.fetch_open_markets()

    ids = {m.external_id for m in markets}
    assert "BAD-MKT" not in ids
    assert ids == {"BTCPRICE-26JUL", "TRUMP2028"}


@pytest.mark.asyncio
@respx.mock
async def test_max_pages_ceiling_is_respected(monkeypatch):
    monkeypatch.setattr(kalshi_module, "MAX_PAGES", 2)

    pages = [
        {"markets": [_make_market(f"M{i}")], "cursor": f"cursor-{i}"}
        for i in range(3)  # 3 pages available, but ceiling is 2
    ]
    route = respx.get("https://trading-api.kalshi.com/trade-api/v2/markets").mock(
        side_effect=[httpx.Response(200, json=p) for p in pages]
    )

    warning_events: list[str] = []

    def _capture_warning(event: str, **_kw: object) -> None:
        warning_events.append(event)

    monkeypatch.setattr(kalshi_module.log, "warning", _capture_warning)

    async with KalshiClient(
        base_url="https://trading-api.kalshi.com/trade-api/v2",
        api_key="test-key",
        sleep=_no_sleep,
    ) as client:
        markets = await client.fetch_open_markets()

    assert route.call_count == 2
    assert len(markets) == 2
    assert {m.external_id for m in markets} == {"M0", "M1"}
    assert "kalshi_pagination_ceiling_hit" in warning_events
