"""R3: the fact-checked digest of unread email (web view and the daily mail).

Each entry: summary, phishing score 0-100 with reasons, checked claims with sources and a verdict link, and links
to Gmail and FactFlow's report. Unread status comes from Gmail. Email text is untrusted: the mailed digest carries
no link or address that came from an email.
"""
import email
import time
from datetime import datetime, timedelta, timezone

import pytest

from test_mail_actions import TEAM, deliver, dispatch, learn_contact, raw_mail


@pytest.fixture
def gm(mail_env):
    from test_mail_agent import connect, sync

    connect(mail_env)
    sync(mail_env, mode="rules")
    return mail_env


def _digest(env, hours=24):
    r = env.client.get(f"/api/agent/digest?hours={hours}")
    assert r.status_code == 200, r.text
    return r.json()


def test_every_unread_email_gets_a_summary_score_reasons_and_links(gm):
    learn_contact(gm, TEAM)
    task = deliver(gm, raw_mail(TEAM, "Budget review", "Please send the Q3 budget numbers by Friday."))
    d = _digest(gm)
    assert d["unread_filter"] == "gmail"
    entry = next(x for x in d["entries"] if x["email_id"] == task["email_id"])
    assert entry["summary"] and entry["summary_source"] in ("ai_reader", "subject_only")
    assert isinstance(entry["phishing_score"], int) and 0 <= entry["phishing_score"] <= 100
    assert entry["label"] in ("SAFE", "SUSPICIOUS", "DANGEROUS")
    assert entry["gmail_url"].startswith("https://mail.google.com/mail/u/0/#all/")
    assert entry["report_url"].endswith(f"/shield/report/{task['email_id']}")
    assert isinstance(entry["claims"], list)


def test_every_email_is_scored_not_just_the_risky_ones(gm):
    learn_contact(gm, TEAM)
    deliver(gm, raw_mail(TEAM, "Lunch", "Lunch at 1?"))
    deliver(gm, raw_mail("security@paypa1-verify.example", "Account locked",
                         "Your account is locked. Verify your password now at http://paypa1-verify.example/login",
                         auth="fail"))
    entries = _digest(gm)["entries"]
    assert len(entries) >= 2 and all("phishing_score" in x for x in entries)
    scores = [x["phishing_score"] for x in entries]
    assert scores == sorted(scores, reverse=True)  # riskiest first
    risky = next(x for x in entries if "locked" in x["subject"].lower())
    assert risky["phishing_score"] > 30 and risky["reasons"]


def test_emails_read_in_gmail_are_left_out(gm):
    learn_contact(gm, TEAM)
    task = deliver(gm, raw_mail(TEAM, "Already read", "Nothing to do."))
    gid = gm.google.mailbox[-1]["id"]  # the Gmail id of the message just delivered
    assert any(x["email_id"] == task["email_id"] for x in _digest(gm)["entries"])
    gm.google.read_ids.add(gid)
    assert all(x["email_id"] != task["email_id"] for x in _digest(gm)["entries"])


def test_claims_carry_their_verdict_sources_and_link(gm):
    from database import connection
    from database.models import Claim, Email, Source, new_slug

    async def seed():
        async with connection.session_factory()() as s:
            claim = Claim(user_id=gm.user_id, input_type="text", raw_input="RBI is withdrawing Rs 10 coins",
                          status="complete", verdict="FALSE", confidence=0.9, slug=new_slug(), is_public=False)
            s.add(claim)
            await s.flush()
            s.add(Source(claim_id=claim.id, name="RBI", url="https://www.rbi.org.in/x", origin="factcheck", tier=1,
                         stance="REFUTES"))
            s.add(Email(user_id=gm.user_id, sha256="0" * 64, pipeline_version="t", status="complete",
                        subject="Coins", from_addr=TEAM, label="SUSPICIOUS", score=40, provider="eml",
                        verdict={"overall": {"label": "SUSPICIOUS", "score": 40, "reasons": ["unverified claim"]},
                                 "components": {"claims": {"items": [{"claim": "RBI is withdrawing Rs 10 coins",
                                                                      "verdict": "FALSE", "credibility": 90,
                                                                      "autopsy_id": claim.id}]}}}))
            await s.commit()
            return claim.slug

    from services import digest

    slug = gm.client.portal.call(seed)
    d = gm.client.portal.call(digest.build, gm.user_id, datetime.now(timezone.utc) - timedelta(hours=1), None)
    entry = next(x for x in d["entries"] if x["subject"] == "Coins")
    claim = entry["claims"][0]
    assert claim["verdict"] == "FALSE" and claim["link"].endswith(f"/v/{slug}")
    assert claim["sources"] == [{"name": "RBI", "url": "https://www.rbi.org.in/x", "stance": "REFUTES", "tier": 1}]
    assert d["unread_filter"] == "not_available"  # said plainly when Gmail cannot tell


def test_another_users_mail_never_appears(gm):
    from database import connection
    from database.models import Email
    from services import digest

    async def foreign():
        async with connection.session_factory()() as s:
            s.add(Email(user_id="x" * 32, sha256="1" * 64, pipeline_version="t", status="complete",
                        subject="Not yours", verdict={"overall": {"label": "SAFE", "score": 1}}))
            await s.commit()

    gm.client.portal.call(foreign)
    d = gm.client.portal.call(digest.build, gm.user_id, datetime.now(timezone.utc) - timedelta(hours=1), None)
    assert all(x["subject"] != "Not yours" for x in d["entries"])


def test_digest_hours_are_validated(gm):
    assert gm.client.get("/api/agent/digest?hours=0").status_code == 422
    assert gm.client.get("/api/agent/digest?hours=1000").status_code == 422


def test_the_mailed_digest_lists_each_email_without_links_from_the_mail(gm, monkeypatch):
    from services import mail_agent, runtime_settings

    assert gm.client.portal.call(mail_agent.maybe_send_digest, gm.user_id) is False  # starts the clock
    learn_contact(gm, TEAM)
    deliver(gm, raw_mail(TEAM, "Visit http://evil.example/now", "Write to boss@evil.example today."))
    gm.client.portal.call(runtime_settings.mark_digest, gm.user_id, datetime.now(timezone.utc) - timedelta(hours=25))
    assert gm.client.portal.call(mail_agent.maybe_send_digest, gm.user_id) is True
    dispatch(gm, monkeypatch)
    msg = next(email.message_from_bytes(x["raw"]) for x in gm.google.sent if b"daily digest" in x["raw"])
    body = msg.get_payload(decode=True).decode()
    assert "/100" in body and "Report: " in body and "Open in Gmail: https://mail.google.com/" in body
    assert "evil.example" not in body and "[link removed]" in body
    assert "emails checked" in body
