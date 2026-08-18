"""Per-fetcher unit tests using respx to mock httpx calls."""

import httpx
import pandas as pd
import respx

from borsa.exceptions import ProviderRateLimited
from borsa.fetchers import yahoo as yahoo_module
from borsa.fetchers.alpha_vantage import AlphaVantageFetcher
from borsa.fetchers.finnhub import FinnhubFetcher
from borsa.fetchers.yahoo import YahooFetcher
from borsa.models import QuoteData

# ── Alpha Vantage ─────────────────────────────────────────────────────────────

AV_SUCCESS = {
    "Global Quote": {
        "01. symbol": "CIBEA",
        "02. open": "50.00",
        "03. high": "51.50",
        "04. low": "49.50",
        "05. price": "51.00",
        "06. volume": "1000000",
        "09. change": "1.00",
        "10. change percent": "2.00%",
    }
}

AV_EMPTY = {"Global Quote": {}}


@respx.mock
async def test_alpha_vantage_returns_quote_on_success() -> None:
    respx.get("https://www.alphavantage.co/query").mock(
        return_value=httpx.Response(200, json=AV_SUCCESS)
    )
    fetcher = AlphaVantageFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert isinstance(result, QuoteData)
    assert result.price == 51.0
    assert result.symbol == "CIBEA"
    assert result.attribution.provider == "Alpha Vantage"


@respx.mock
async def test_alpha_vantage_returns_none_on_empty_response() -> None:
    respx.get("https://www.alphavantage.co/query").mock(
        return_value=httpx.Response(200, json=AV_EMPTY)
    )
    fetcher = AlphaVantageFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is None


@respx.mock
async def test_alpha_vantage_returns_none_on_error_message() -> None:
    respx.get("https://www.alphavantage.co/query").mock(
        return_value=httpx.Response(200, json={"Error Message": "Invalid API call."})
    )
    fetcher = AlphaVantageFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is None


@respx.mock
async def test_alpha_vantage_raises_on_rate_limit_note() -> None:
    respx.get("https://www.alphavantage.co/query").mock(
        return_value=httpx.Response(200, json={"Note": "API call frequency exceeded."})
    )
    fetcher = AlphaVantageFetcher(api_key="testkey")
    try:
        await fetcher.fetch_quote("CIBEA")
    except ProviderRateLimited as exc:
        assert exc.provider == "alpha_vantage"
    else:
        raise AssertionError("expected ProviderRateLimited")


@respx.mock
async def test_alpha_vantage_returns_none_on_http_error() -> None:
    respx.get("https://www.alphavantage.co/query").mock(return_value=httpx.Response(500))
    fetcher = AlphaVantageFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is None


# ── Finnhub ───────────────────────────────────────────────────────────────────

FH_SUCCESS = {"c": 51.0, "d": 1.0, "dp": 2.0, "h": 51.5, "l": 49.5, "o": 50.0, "pc": 50.0}
FH_ZERO = {"c": 0, "d": 0, "dp": 0}


@respx.mock
async def test_finnhub_returns_quote_on_success() -> None:
    respx.get("https://finnhub.io/api/v1/quote").mock(
        return_value=httpx.Response(200, json=FH_SUCCESS)
    )
    fetcher = FinnhubFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert isinstance(result, QuoteData)
    assert result.price == 51.0
    assert result.attribution.provider == "Finnhub"


@respx.mock
async def test_finnhub_returns_none_on_zero_price() -> None:
    respx.get("https://finnhub.io/api/v1/quote").mock(
        return_value=httpx.Response(200, json=FH_ZERO)
    )
    fetcher = FinnhubFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is None


@respx.mock
async def test_finnhub_returns_none_on_403() -> None:
    respx.get("https://finnhub.io/api/v1/quote").mock(return_value=httpx.Response(403))
    fetcher = FinnhubFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is None


@respx.mock
async def test_finnhub_raises_on_429() -> None:
    respx.get("https://finnhub.io/api/v1/quote").mock(return_value=httpx.Response(429))
    fetcher = FinnhubFetcher(api_key="testkey")
    try:
        await fetcher.fetch_quote("CIBEA")
    except ProviderRateLimited as exc:
        assert exc.provider == "finnhub"
    else:
        raise AssertionError("expected ProviderRateLimited")


@respx.mock
async def test_finnhub_change_percent_formatted() -> None:
    respx.get("https://finnhub.io/api/v1/quote").mock(
        return_value=httpx.Response(200, json=FH_SUCCESS)
    )
    fetcher = FinnhubFetcher(api_key="testkey")
    result = await fetcher.fetch_quote("CIBEA")
    assert result is not None
    assert result.change_percent == "2.00%"


# ── Yahoo Finance ─────────────────────────────────────────────────────────────


def test_yahoo_download_uses_wider_quote_period(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_download(*args, **kwargs):
        calls.append(kwargs)
        return pd.DataFrame()

    monkeypatch.setattr(yahoo_module.yf, "download", fake_download)

    yahoo_module._download("NARE.CA")

    assert calls[0]["period"] == "1mo"


async def test_yahoo_fetcher_uses_latest_valid_close(monkeypatch) -> None:
    hist = pd.DataFrame(
        {
            "Close": [None, 10.0, 11.5],
            "High": [None, 10.5, 12.0],
            "Low": [None, 9.5, 11.0],
            "Volume": [None, 1000, 2000],
        }
    )

    def fake_download(ticker: str):
        assert ticker == "NARE.CA"
        return hist

    monkeypatch.setattr(yahoo_module, "_download", fake_download)

    result = await YahooFetcher().fetch_quote("NARE")

    assert result is not None
    assert result.price == 11.5
    assert result.change == 1.5
    assert result.api_symbol == "NARE.CA"
