"""OpenAI as the backup model provider: used only when Groq fails for good, switched off when it has no credits."""
import asyncio

import httpx
import openai
import pytest

from config import settings
from models import groq_client
from models.groq_client import LLMError, LLMResult


@pytest.fixture
def backup(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setattr(settings, "OPENAI_JUDGE", False)
    monkeypatch.setattr(groq_client, "_backup_off_until", 0.0)
    calls = []

    async def fake_openai(system, user, max_tokens):
        calls.append(max_tokens)
        return LLMResult(data={"from": "openai"}, model="gpt-test", ms=1, tokens=1)

    monkeypatch.setattr(groq_client, "call_openai", fake_openai)
    return calls


async def _ok(*a, **k):
    return LLMResult(data={"from": "groq"}, model="groq", ms=1, tokens=1)


async def _down(*a, **k):
    raise LLMError("Nano model call failed: rate limited")


def test_groq_first_when_it_works(backup, monkeypatch):
    monkeypatch.setattr(groq_client, "_groq_nano", _ok)
    assert asyncio.run(groq_client.call_nano("s", "u")).data == {"from": "groq"} and backup == []


@pytest.mark.parametrize("name, fn", [("_groq_nano", "call_nano"), ("_groq_judge", "call_judge"), ("_groq_ultra", "call_ultra")])
def test_failed_groq_call_moves_to_openai(backup, monkeypatch, name, fn):
    monkeypatch.setattr(groq_client, name, _down)
    assert asyncio.run(getattr(groq_client, fn)("s", "u")).data == {"from": "openai"} and len(backup) == 1


def test_without_a_key_the_groq_error_stands(backup, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(groq_client, "_groq_nano", _down)
    with pytest.raises(LLMError, match="Nano model"):
        asyncio.run(groq_client.call_nano("s", "u"))
    assert backup == []


def test_openai_judge_goes_first_when_chosen(backup, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_JUDGE", True)
    monkeypatch.setattr(groq_client, "_groq_judge", _ok)
    assert asyncio.run(groq_client.call_judge("s", "u")).data == {"from": "openai"}


def test_no_credits_switches_the_backup_off(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setattr(groq_client, "_backup_off_until", 0.0)
    resp = httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))

    class Completions:
        async def create(self, **params):
            assert "temperature" not in params and params["max_completion_tokens"] >= 100
            raise openai.RateLimitError("You have no credits remaining", response=resp,
                                        body={"code": "insufficient_quota"})

    class Fake:
        chat = type("Chat", (), {"completions": Completions()})()

    monkeypatch.setattr(groq_client, "openai_client", lambda: Fake())
    with pytest.raises(LLMError):
        asyncio.run(groq_client.call_openai("s", "u", 100))
    assert not groq_client.backup_ready()
