"""Evidence that still works on a cloud host: the Bing News and Google News RSS providers, the tiering of
certified fact-checkers, and the switch to the larger model when the fast one is rate limited."""
import asyncio
from unittest.mock import AsyncMock

import httpx
import openai
import pytest

from services import news_service
from services.tiers import tier_for

BING_RSS = b"""<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
<item><title>Chandrayaan-3 lands near the Moon&#39;s south pole</title>
<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid=1&amp;url=https%3a%2f%2fwww.ndtv.com%2findia-news%2fchandrayaan-3-lands-123&amp;c=1</link>
<description>India became the &lt;b&gt;first&lt;/b&gt; country to land near the south pole.</description>
<pubDate>Wed, 23 Aug 2023 12:34:00 GMT</pubDate></item>
<item><title>Bing's own page</title><link>http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fwww.bing.com%2fnews</link></item>
<item><title>No link</title></item>
</channel></rss>"""

GOOGLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>No, UNESCO did not declare Jana Gana Mana the best anthem - Vishvas News</title>
<link>https://news.google.com/rss/articles/CBMiabc?oc=5</link>
<pubDate>Thu, 14 Mar 2024 07:00:00 GMT</pubDate>
<source url="https://www.vishvasnews.com">Vishvas News</source></item>
<item><title>Without a publisher</title><link>https://news.google.com/rss/articles/x</link></item>
</channel></rss>"""


def _serve(monkeypatch, body: bytes, status: int = 200):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, content=body, headers={"content-type": "application/rss+xml"})

    real = httpx.AsyncClient

    def client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(news_service.httpx, "AsyncClient", client)
    return seen


def test_bing_news_returns_the_real_article_address(monkeypatch):
    seen = _serve(monkeypatch, BING_RSS)
    rows = asyncio.run(news_service.search_bing_news("chandrayaan 3 landing"))
    assert seen[0].url.params["format"] == "rss" and seen[0].url.params["q"] == "chandrayaan 3 landing"
    assert rows == [{
        "origin": "bingnews", "name": "ndtv.com", "url": "https://www.ndtv.com/india-news/chandrayaan-3-lands-123",
        "title": "Chandrayaan-3 lands near the Moon's south pole",
        "snippet": "India became the first country to land near the south pole.", "published_at": "2023-08-23",
    }]
    assert tier_for(rows[0]["url"]) == 2


def test_google_news_tiers_by_the_publisher_not_the_google_link(monkeypatch):
    _serve(monkeypatch, GOOGLE_RSS)
    rows = asyncio.run(news_service.search_google_news("unesco jana gana mana"))
    assert len(rows) == 1
    row = rows[0]
    assert row["url"].startswith("https://news.google.com/") and row["tier_url"] == "https://www.vishvasnews.com"
    assert row["title"] == "No, UNESCO did not declare Jana Gana Mana the best anthem" and row["name"] == "Vishvas News"
    assert tier_for(row["url"]) == 3 and tier_for(row["tier_url"]) == 2


@pytest.mark.parametrize("body,status,reason", [(b"", 429, "HTTP 429"), (b"<html>blocked</html", 200, "ParseError")])
def test_a_failing_news_feed_is_an_evidence_gap_not_a_crash(monkeypatch, body, status, reason):
    _serve(monkeypatch, body, status)
    errors = []
    assert asyncio.run(news_service.search_bing_news("x", errors=errors)) == []
    assert errors == [f"Bing News search unavailable ({reason})"]


@pytest.mark.parametrize("url", ["https://www.vishvasnews.com/x", "https://english.factcrescendo.com/x",
                                 "https://www.indiatoday.in/fact-check/x", "https://newsmeter.in/x",
                                 "https://www.hindustantimes.com/x", "https://www.livemint.com/x"])
def test_certified_fact_checkers_and_national_newsrooms_are_tier_2(url):
    assert tier_for(url) == 2


def test_news_search_results_are_tiered_by_publisher_and_deduplicated(monkeypatch):
    from agents import source_tracer
    from agents.context import PipelineContext

    google = [{"origin": "googlenews", "name": "Vishvas News", "url": "https://news.google.com/rss/articles/a",
               "tier_url": "https://www.vishvasnews.com", "title": "UNESCO did not rank anthems", "snippet": "",
               "published_at": None},
              {"origin": "googlenews", "name": "Vishvas News", "url": "https://news.google.com/rss/articles/b",
               "tier_url": "https://www.vishvasnews.com", "title": "UNESCO did not rank anthems!", "snippet": "",
               "published_at": None}]
    monkeypatch.setattr(source_tracer, "search_google_news", AsyncMock(return_value=google))
    for name in ("search_internal_kb", "search_gdelt", "search_factchecks", "search_newsapi", "search_duckduckgo",
                 "search_bing_news"):
        monkeypatch.setattr(source_tracer, name, AsyncMock(return_value=[]))
    ctx = PipelineContext(request_id="r", raw_text="UNESCO named Jana Gana Mana the best anthem", input_type="text")
    ctx.claim = ctx.raw_text
    items = asyncio.run(source_tracer._gather(ctx))
    assert len(items) == 1 and items[0]["tier"] == 2


class _RateLimited(openai.RateLimitError):
    def __init__(self):
        request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        super().__init__("Rate limit reached on tokens per minute (TPM)",
                         response=httpx.Response(429, request=request), body=None)


def test_a_rate_limited_fast_model_switches_to_the_large_model_at_once(monkeypatch):
    from config import settings
    from models import groq_client

    calls = []

    async def once(model, effort, system, user, max_tokens, temperature):
        calls.append(model)
        if model == settings.NANO_MODEL:
            raise _RateLimited()
        return groq_client.LLMResult(data={"ok": True}, model=model, ms=1, tokens=1)

    monkeypatch.setattr(groq_client, "_chat_json_no_rate_wait", once)
    monkeypatch.setattr(groq_client, "_chat_json", once)
    res = asyncio.run(groq_client.call_nano("system", "user"))
    assert res.data == {"ok": True} and res.model == settings.ULTRA_MODEL
    assert calls == [settings.NANO_MODEL, settings.ULTRA_MODEL]


def test_the_fast_model_does_not_wait_out_a_rate_limit(monkeypatch):
    """The no-wait wrapper raises a rate limit on the first try instead of sleeping and retrying."""
    from models import groq_client

    attempts = []

    async def create(**kwargs):
        attempts.append(kwargs["model"])
        raise _RateLimited()

    fake = type("C", (), {"chat": type("Ch", (), {"completions": type("Co", (), {"create": staticmethod(create)})()})()})()
    monkeypatch.setattr(groq_client, "client", lambda: fake)
    with pytest.raises(openai.RateLimitError):
        asyncio.run(groq_client._chat_json_no_rate_wait("m", "low", "s", "u", 10, 0.2))
    assert attempts == ["m"]


def test_a_provider_that_just_failed_is_skipped_for_a_while(monkeypatch):
    """DuckDuckGo times out on every check from a cloud host; after one failure it is paused, not waited for."""
    from config import settings

    monkeypatch.setattr(settings, "DUCKDUCKGO_ENABLED", True)  # off by default; the pause is what is tested
    monkeypatch.setattr(news_service, "_paused_until", {})
    calls = []

    def slow_fail(query, limit):
        calls.append(query)
        raise TimeoutError("timed out")

    monkeypatch.setattr(news_service, "_ddg_sync", slow_fail)
    first, second = [], []
    assert asyncio.run(news_service.search_duckduckgo("a", errors=first)) == []
    assert asyncio.run(news_service.search_duckduckgo("b", errors=second)) == []
    assert calls == ["a"]
    assert first == ["DuckDuckGo search unavailable (timed out)"]
    assert second == ["DuckDuckGo search unavailable (paused after a recent failure)"]
    monkeypatch.setattr(news_service, "_paused_until", {"DuckDuckGo": 0.0})
    asyncio.run(news_service.search_duckduckgo("c", errors=[]))
    assert calls == ["a", "c"]


def test_long_source_fields_are_cut_to_fit_their_columns():
    """Production (PostgreSQL) crashed whole checks with "value too long for type character varying(255)" when a
    fact-checker's rating was a full sentence; SQLite in tests accepts any length, so the limit is checked here."""
    from agents.orchestrator import fit_columns
    from database.models import Source

    row = fit_columns(Source, claim_id="c1", name="N" * 400, url="https://news.google.com/rss/articles/" + "x" * 900,
                      origin="googlenews", tier=2, credibility=0.8, stance="REFUTES", rating="False: " + "r" * 600,
                      published_at="2026-12-04" + " " * 100)
    columns = Source.__table__.columns
    for key in ("name", "rating", "published_at"):
        assert len(getattr(row, key)) <= columns[key].type.length
    assert len(row.url) > 900  # unlimited columns are left alone
    assert row.rating.startswith("False: ")


def _all_providers(monkeypatch, **overrides):
    from agents import source_tracer

    names = ("search_internal_kb", "search_gdelt", "search_factchecks", "search_newsapi", "search_duckduckgo",
             "search_bing_news", "search_google_news")
    mocks = {n: overrides.get(n, AsyncMock(return_value=[])) for n in names}
    for n, m in mocks.items():
        monkeypatch.setattr(source_tracer, n, m)
    return mocks


def _ctx(text="RBI will ban all 10 rupee coins from tomorrow"):
    from agents.context import PipelineContext

    ctx = PipelineContext(request_id="r", raw_text=text, input_type="text")
    ctx.claim = text
    return ctx


def test_the_same_search_is_answered_from_the_cache_so_the_same_claim_gets_the_same_evidence(monkeypatch):
    from agents import source_tracer

    row = {"origin": "bingnews", "name": "ndtv.com", "url": "https://www.ndtv.com/rs10", "title": "All Rs 10 coins valid: RBI",
           "snippet": "", "published_at": None}
    bing = AsyncMock(return_value=[row])
    _all_providers(monkeypatch, search_bing_news=bing)
    first = asyncio.run(source_tracer._gather(_ctx()))
    calls = bing.await_count
    ctx = _ctx()
    second = asyncio.run(source_tracer._gather(ctx))
    assert bing.await_count == calls  # no second request
    assert [r["url"] for r in first] == [r["url"] for r in second]
    assert any(r["cached"] for r in ctx.search_log if r["provider"] == "Bing News")


def test_a_failed_search_is_reported_as_failed_not_as_no_results(monkeypatch):
    from agents import source_tracer

    async def down(*a, errors=None, **k):
        errors.append("Bing News search unavailable (HTTP 429)")
        return []

    _all_providers(monkeypatch, search_bing_news=down)
    ctx = _ctx()
    asyncio.run(source_tracer._gather(ctx))
    statuses = {r["provider"]: r["status"] for r in ctx.search_log}
    assert statuses["Bing News"] == "failed" and statuses["Google News"] == "no_results"
    assert ctx.search_status == "partial"

    source_tracer.clear_search_cache()
    everything_down = {n: down for n in ("search_gdelt", "search_factchecks", "search_newsapi", "search_duckduckgo",
                                         "search_bing_news", "search_google_news")}
    _all_providers(monkeypatch, **everything_down)
    ctx = _ctx()
    asyncio.run(source_tracer._gather(ctx))
    assert ctx.search_status == "failed"

    from agents.orchestrator import apply_gate

    ctx.verdict, ctx.confidence = "UNVERIFIED", 0.0
    apply_gate(ctx)
    assert ctx.gate_reasons[0].startswith("The evidence search could not run")


def test_one_outlet_cannot_fill_the_list_before_other_publishers_are_heard():
    from agents.source_tracer import publishers_first

    rows = [{"url": f"https://www.news18.com/{i}", "tier": 2} for i in range(5)] + \
           [{"url": "https://www.ndtv.com/a", "tier": 2}, {"url": "https://www.thehindu.com/b", "tier": 2}]
    order = [r["url"] for r in publishers_first(rows)]
    assert order[:3] == ["https://www.news18.com/0", "https://www.ndtv.com/a", "https://www.thehindu.com/b"]
    assert len(order) == 7


def test_only_a_few_checks_run_at_once_and_the_rest_wait_their_turn(monkeypatch):
    from agents import orchestrator
    from config import settings

    monkeypatch.setattr(settings, "MAX_CONCURRENT_CHECKS", 2)
    monkeypatch.setattr(orchestrator, "_slots", {})
    running, peak = 0, 0

    async def fake_pipeline(request_id, run):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.05)
        running -= 1

    monkeypatch.setattr(orchestrator, "_pipeline", fake_pipeline)
    monkeypatch.setattr(orchestrator, "Run", lambda rid: None)

    async def burst():
        await asyncio.gather(*(orchestrator.run_pipeline(f"r{i}") for i in range(6)))

    asyncio.run(burst())
    assert peak == 2
