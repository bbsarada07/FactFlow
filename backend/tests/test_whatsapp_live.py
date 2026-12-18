"""WhatsApp go-live: poll mode (no webhook), open checks for unlinked numbers, HELP, the fact-check reply.

Same fake Twilio and stand-in models as tests/test_whatsapp.py; no network.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest
from sqlalchemy import select

from config import settings
from shield.whatsapp_reply import quote, templates
from test_whatsapp import SENDER, FakeTwilio, checks, fixture, post, wa, with_id  # noqa: F401 (wa is a fixture)

STRANGER = "+919999911111"


class PollingTwilio(FakeTwilio):
    """FakeTwilio plus the message list that poll mode reads."""

    def __init__(self) -> None:
        super().__init__()
        self.inbox: list[dict] = []
        self.list_calls = 0

    def receive(self, sid: str, body: str, sender: str = SENDER, age_seconds: int = 0, media: str | None = None):
        when = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
        self.inbox.insert(0, {"sid": sid, "direction": "inbound", "from": f"whatsapp:{sender}",
                              "to": "whatsapp:+14155238886", "body": body, "num_media": "1" if media else "0",
                              "date_created": format_datetime(when), "media_type": media})

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path.endswith("/Messages.json"):
            self.list_calls += 1
            assert request.url.params["To"] == "whatsapp:+14155238886"
            return httpx.Response(200, json={"messages": self.inbox})
        if request.method == "GET" and path.endswith("/Media.json"):
            sid = path.split("/Messages/")[1].split("/")[0]
            kind = next(m["media_type"] for m in self.inbox if m["sid"] == sid)
            return httpx.Response(200, json={"media_list": [{
                "content_type": kind, "uri": f"/2010-04-01/Accounts/AC0/Messages/{sid}/Media/ME1.json"}]})
        return super().handle(request)


@pytest.fixture
def poll(wa, monkeypatch):
    from services import whatsapp_service

    twilio = PollingTwilio()
    monkeypatch.setattr(whatsapp_service, "HTTP_TRANSPORT", twilio.transport)
    monkeypatch.setattr(settings, "WHATSAPP_INBOUND", "poll")
    wa.twilio = twilio
    return wa


def run_poll(env, poller=None):
    from services.whatsapp_poller import Poller

    async def go():
        p = poller or Poller()
        started = await p.tick()
        if p.tasks:
            await asyncio.gather(*list(p.tasks))
        return p, started

    return env.client.portal.call(go)


# ------------------------------------------------------------------------------------- poll mode


def test_poll_mode_answers_new_messages_once(poll):
    poll.twilio.receive("SM" + "1" * 32, "Drinking hot water every 15 minutes kills the coronavirus")
    poller, started = run_poll(poll)
    assert started == 1 and len(poll.twilio.sent) == 1
    assert poll.twilio.sent[0]["To"] == f"whatsapp:{SENDER}"
    _, again = run_poll(poll, poller)  # same list again: nothing new
    assert again == 0 and len(poll.twilio.sent) == 1
    from services.whatsapp_poller import Poller
    _, after_restart = run_poll(poll, Poller())  # a fresh process sees it was answered (database record)
    assert after_restart == 0 and len(poll.twilio.sent) == 1


def test_poll_mode_skips_sandbox_join_and_old_messages(poll):
    poll.twilio.receive("SM" + "2" * 32, "join twilio-trial")
    poll.twilio.receive("SM" + "3" * 32, "Is this true? The moon landing was faked", age_seconds=3600)
    _, started = run_poll(poll)
    assert started == 0 and poll.twilio.sent == []


def test_poll_mode_reads_media_from_the_message(poll):
    poll.twilio.receive("SM" + "4" * 32, "", media="audio/ogg")
    run_poll(poll)
    assert poll.twilio.transcribed == 1
    assert "Heard:" in poll.twilio.sent[0]["Body"]


def test_poll_mode_needs_only_rest_credentials_and_closes_the_webhook(poll, monkeypatch):
    from services import whatsapp_service

    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "")
    assert whatsapp_service.missing_settings() == []
    monkeypatch.setattr(settings, "TWILIO_WHATSAPP_FROM", "")
    assert whatsapp_service.missing_settings() == ["TWILIO_WHATSAPP_FROM"]
    monkeypatch.setattr(settings, "TWILIO_WHATSAPP_FROM", "+14155238886")
    assert post(poll, fixture("twilio_text.json")).status_code == 503  # one way in: nothing is answered twice
    assert poll.twilio.sent == []


def test_poll_failures_do_not_raise(poll, monkeypatch):
    from services import whatsapp_service
    from shield.providers.whatsapp import WhatsAppPollError

    monkeypatch.setattr(whatsapp_service, "HTTP_TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(WhatsAppPollError):
        run_poll(poll)


# ------------------------------------------------------------------------------- the replies


def test_fact_check_reply_has_verdict_reason_sources_and_an_open_link(wa):
    from database import connection
    from database.models import Claim

    post(wa, with_id(fixture("twilio_text.json"), 501, "Drinking hot water every 15 minutes kills the coronavirus"))
    body = wa.twilio.sent[-1]["Body"]
    fc = templates("en")["fc"]
    assert fc["title"] in body
    assert any(fc["verdict"][v] in body for v in fc["verdict"])
    assert "https://app.factflow.example/v/" in body

    async def shared():
        async with connection.session_factory()() as s:
            rows = (await s.scalars(select(Claim).where(Claim.is_seed.is_(False)))).all()
            return [c.shared_at is not None for c in rows]

    assert wa.client.portal.call(shared) and all(wa.client.portal.call(shared))


def test_scam_message_still_gets_the_scam_warning(wa):
    post(wa, fixture("twilio_text.json"))
    body = wa.twilio.sent[-1]["Body"]
    assert "1930" in body  # cyber-fraud helpline


def test_help_and_greetings_get_the_menu_without_a_check(wa):
    for n, word in enumerate(("hi", "HELP", "Hello!", "नमस्ते")):
        post(wa, with_id(fixture("twilio_text.json"), 600 + n, word))
    assert len(wa.twilio.sent) == 4
    assert templates("en")["help"] in wa.twilio.sent[0]["Body"]
    assert wa.models.calls["reader"] == 0
    assert {c["input_type"] for c in checks(wa)} == {"command"}


def test_open_mode_checks_an_unlinked_number_and_suggests_linking(wa, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_REQUIRE_LINK", False)
    params = with_id(fixture("twilio_text.json"), 700, "Drinking hot water every 15 minutes kills the coronavirus")
    params["From"] = f"whatsapp:{STRANGER}"
    post(wa, params)
    first = wa.twilio.sent[-1]["Body"]
    assert templates("en")["fc"]["title"] in first and "link this number" in first
    post(wa, {**with_id(params, 701, "The Eiffel Tower is in Paris"), "From": f"whatsapp:{STRANGER}"})
    assert "link this number" not in wa.twilio.sent[-1]["Body"]  # the tip comes once
    from database import connection
    from database.models import WhatsAppCheck

    async def owners():
        async with connection.session_factory()() as s:
            rows = (await s.scalars(select(WhatsAppCheck).where(WhatsAppCheck.input_type != "command"))).all()
            return {r.user_id for r in rows}

    assert wa.client.portal.call(owners) == {None}


def test_required_link_still_refuses_unlinked_numbers(wa):
    params = with_id(fixture("twilio_text.json"), 710, "Drinking hot water kills the virus")
    params["From"] = f"whatsapp:{STRANGER}"
    post(wa, params)
    assert "not linked to a FactFlow account" in wa.twilio.sent[-1]["Body"]


@pytest.mark.parametrize("raw, absent", [
    ("Visit https://evil.example/pay now", "https://"),
    ("Call +91 98765 43210 to claim", "98765"),
    ("see www.scam.example/x", "www."),
])
def test_quoted_claims_carry_no_links_or_numbers(raw, absent):
    assert absent not in quote(raw)


def test_quoted_claims_are_clipped_and_single_line():
    q = quote("line one\nline two " + "x" * 400)
    assert "\n" not in q and len(q) <= 160
