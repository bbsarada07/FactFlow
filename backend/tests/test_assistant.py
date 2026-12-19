"""The floating assistant: only actions from the fixed menu reach the website, and nothing that acts on mail."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from api import assistant
from api.assistant import clean_actions


def test_only_menu_actions_survive():
    raw = [
        {"type": "navigate", "page": "needs_you"},
        {"type": "navigate", "page": "../../admin"},
        {"type": "approve", "id": "x"},
        {"type": "run_demo", "name": "04_white_on_white_injection"},
        {"type": "run_demo", "name": "rm -rf"},
        {"type": "set_language", "language": "te"},
    ]
    out = clean_actions(raw)
    assert out == [
        {"type": "navigate", "page": "needs_you", "path": "/shield/approvals"},
        {"type": "run_demo", "name": "04_white_on_white_injection"},
        {"type": "set_language", "language": "te"},
    ]


def test_at_most_three_actions_and_sync_needs_gmail():
    many = [{"type": "start_guide"}] * 5
    assert len(clean_actions(many)) == 3
    assert clean_actions([{"type": "sync_mail"}], gmail_connected=False) == []
    assert clean_actions([{"type": "sync_mail"}], gmail_connected=True) == [{"type": "sync_mail"}]
    assert clean_actions("not a list") == []


def test_endpoint_returns_reply_and_clean_actions(monkeypatch):
    import main

    fake = AsyncMock(return_value=SimpleNamespace(data={
        "reply": "Opening the demo for you.",
        "actions": [{"type": "run_demo", "name": "04_white_on_white_injection"}, {"type": "send_email"}],
    }))
    monkeypatch.setattr(assistant, "call_nano", fake)
    with TestClient(main.app) as client:
        r = client.post("/api/assistant", json={"messages": [{"role": "user", "content": "show me the demo"}],
                                                "context": {"interface_language": "en"}},
                        headers={"X-CSRF-Token": "test-csrf"})
    assert r.status_code == 200, r.text
    assert r.json() == {"reply": "Opening the demo for you.",
                        "actions": [{"type": "run_demo", "name": "04_white_on_white_injection"}]}


def test_model_down_is_a_clear_503(monkeypatch):
    import main

    monkeypatch.setattr(assistant, "call_nano", AsyncMock(side_effect=RuntimeError("down")))
    with TestClient(main.app) as client:
        r = client.post("/api/assistant", json={"messages": [{"role": "user", "content": "hi"}]},
                        headers={"X-CSRF-Token": "test-csrf"})
    assert r.status_code == 503
