"""Groq's daily quota: a used-up model is skipped at once (no waiting), and the Gemini text backup takes the call."""
import asyncio

import httpx
import openai
import pytest

from config import settings
from models import groq_client
from models.groq_client import DailyLimitError, LLMError, LLMResult

DAILY = ("Rate limit reached for model `openai/gpt-oss-20b` in organization `org_x` service tier `on_demand` on "
         "requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 7m12.48s.")
MINUTE = ("Rate limit reached for model `openai/gpt-oss-20b` on tokens per minute (TPM): Limit 8000, Used 7900, "
          "Requested 400. Please try again in 2.5s.")


def _rate_limit(message: str) -> openai.RateLimitError:
    resp = httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"))
    return openai.RateLimitError(message, response=resp, body=None)


class _Completions:
    def __init__(self, error):
        self.error, self.calls = error, 0

    async def create(self, **params):
        self.calls += 1
        raise self.error


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(groq_client, "_day_off", {})
    monkeypatch.setattr(groq_client, "_gemini_off_until", 0.0)
    monkeypatch.setattr(groq_client, "_backup_off_until", 0.0)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_TEXT_BACKUP", False)


def _fake_groq(monkeypatch, error):
    completions = _Completions(error)
    fake = type("Fake", (), {"chat": type("Chat", (), {"completions": completions})()})()
    monkeypatch.setattr(groq_client, "client", lambda: fake)
    return completions


@pytest.mark.parametrize("text, seconds", [("Please try again in 7m12.48s.", 432.48), ("try again in 1h2m3s", 3723),
                                           ("try again in 40s", 40), ("try again in 450ms", None), ("no hint", None)])
def test_wait_hint_is_read(text, seconds):
    got = groq_client._seconds(text)
    assert got == pytest.approx(seconds) if seconds else got is None


def test_daily_limit_is_not_retried_and_the_model_is_skipped_after(monkeypatch):
    completions = _fake_groq(monkeypatch, _rate_limit(DAILY))
    with pytest.raises(DailyLimitError):
        asyncio.run(groq_client._chat_json(settings.NANO_MODEL, "", "s", "u", 100, 0.2))
    assert completions.calls == 1  # no retries against a limit that lasts minutes to hours
    assert groq_client.day_limited(settings.NANO_MODEL)
    with pytest.raises(DailyLimitError):
        asyncio.run(groq_client._chat_json(settings.NANO_MODEL, "", "s", "u", 100, 0.2))
    assert completions.calls == 1  # skipped without a request


def test_a_per_minute_limit_is_not_mistaken_for_a_daily_one():
    assert not groq_client._is_daily_limit(_rate_limit(MINUTE))
    assert groq_client._is_daily_limit(_rate_limit(DAILY))


def test_nano_daily_limit_falls_through_to_the_gemini_backup(monkeypatch):
    _fake_groq(monkeypatch, _rate_limit(DAILY))
    monkeypatch.setattr(settings, "GEMINI_TEXT_BACKUP", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key-not-a-secret")

    async def fake_gemini(system, user, max_tokens):
        return LLMResult(data={"from": "gemini"}, model="gemini-test", ms=1, tokens=1)

    monkeypatch.setattr(groq_client, "call_gemini_text", fake_gemini)
    result = asyncio.run(groq_client.call_nano("s", "u"))
    assert result.data == {"from": "gemini"}
    assert groq_client.day_limited(settings.NANO_MODEL) and groq_client.day_limited(settings.ULTRA_MODEL)


def test_gemini_backup_is_off_unless_chosen(monkeypatch):
    _fake_groq(monkeypatch, _rate_limit(DAILY))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key-not-a-secret")
    called = []

    async def fake_gemini(*a):
        called.append(1)
        return LLMResult(data={}, model="g", ms=1, tokens=1)

    monkeypatch.setattr(groq_client, "call_gemini_text", fake_gemini)
    with pytest.raises(LLMError):
        asyncio.run(groq_client.call_nano("s", "u"))
    assert called == []


def test_openai_then_gemini_order(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setattr(settings, "GEMINI_TEXT_BACKUP", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key-not-a-secret")
    order = []

    async def down(*a, **k):
        raise LLMError("groq down")

    async def openai_down(*a):
        order.append("openai")
        raise LLMError("OpenAI call failed: no credits")

    async def gemini_ok(*a):
        order.append("gemini")
        return LLMResult(data={"from": "gemini"}, model="g", ms=1, tokens=1)

    monkeypatch.setattr(groq_client, "_groq_ultra", down)
    monkeypatch.setattr(groq_client, "call_openai", openai_down)
    monkeypatch.setattr(groq_client, "call_gemini_text", gemini_ok)
    assert asyncio.run(groq_client.call_ultra("s", "u")).data == {"from": "gemini"}
    assert order == ["openai", "gemini"]


def test_gemini_rate_limit_pauses_it_briefly(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_TEXT_BACKUP", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key-not-a-secret")
    completions = _Completions(_rate_limit("Resource has been exhausted (e.g. check quota)."))
    fake = type("Fake", (), {"chat": type("Chat", (), {"completions": completions})()})()
    monkeypatch.setattr(groq_client, "gemini_text_client", lambda: fake)
    with pytest.raises(LLMError):
        asyncio.run(groq_client.call_gemini_text("s", "u", 100))
    assert not groq_client.gemini_backup_ready()
