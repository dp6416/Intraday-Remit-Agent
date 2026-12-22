"""Offline tests for the ENTSO-E cache, the zone mapping and the news formatter. No network calls."""

import pytest

from remit_agent import config, market_data
from remit_agent.tools import _zones, format_news


@pytest.fixture(autouse=True)
def clean_cache(monkeypatch):
    monkeypatch.setattr(market_data, "_CACHE", {})
    monkeypatch.setattr(config, "ENTSOE_API_TOKEN", "dummy-token-for-tests")


def test_first_call_is_live_and_second_is_cached():
    calls = []

    def fetch():
        calls.append(1)
        return "summary"

    assert "live" in market_data.cached("k", fetch)
    assert "cached" in market_data.cached("k", fetch)
    assert len(calls) == 1


def test_failure_without_cache_gives_a_clear_message():
    def boom():
        raise RuntimeError("https://example/api?securityToken=SECRET")

    message = market_data.cached("k", boom)
    assert "unavailable" in message
    assert "SECRET" not in message and "http" not in message


def test_stale_snapshot_is_used_and_labelled_when_the_fetch_fails(monkeypatch):
    market_data.cached("k", lambda: "old summary")
    monkeypatch.setattr(config, "ENTSOE_CACHE_TTL_S", -1)   # make the cached entry too old

    def boom():
        raise TimeoutError

    message = market_data.cached("k", boom)
    assert "old summary" in message
    assert "STALE" in message


def test_missing_token_is_reported(monkeypatch):
    monkeypatch.setattr(config, "ENTSOE_API_TOKEN", None)

    def boom():
        raise RuntimeError("ENTSOE_API_TOKEN is not set")

    assert "not configured" in market_data.cached("k", boom)


def test_zone_mapping():
    assert _zones("CH-DE") == ("CH", "DE_LU")
    assert _zones("ch-it") == ("CH", "IT_NORD")
    assert _zones("DE") == ("DE_LU", "DE_LU")
    with pytest.raises(ValueError):
        _zones("")


def test_format_news_marks_results_as_data_and_handles_empty():
    assert "No results" in format_news([])
    text = format_news([{"title": "T", "url": "https://x.test", "content": "body", "published_date": "2026-03-01"}])
    assert text.startswith("<web_results>") and text.endswith("</web_results>")
    assert "2026-03-01" in text and "https://x.test" in text
    assert "date unknown" in format_news([{"title": "T", "url": "u", "content": "c"}])
