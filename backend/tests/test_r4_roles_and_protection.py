"""R4: roles and protection, with real sign-in (Google sign-in against a fake Google, real sessions and CSRF).

One place for the brief's list: owner on own data, owner trying admin routes (403), admin reading every audit
record, cross-user access (404, as if missing), rate limits (429 with Retry-After), invalid input (422) and safe
errors (500 without internals), and no secret in any response or log line. More isolation cases live in
tests/test_accounts.py (lists, streams, approvals, files, shared verdicts) and are not repeated here.
"""
import pytest
from loguru import logger

from test_accounts import analyse, browser, env, sign_in  # noqa: F401 - env is the shared fixture

pytestmark = pytest.mark.real_auth

ADMIN = "admin@example.com"  # ADMIN_EMAILS in the env fixture


def test_owner_reads_and_changes_their_own_data(env):
    a = sign_in(env, "owner-a@example.com")
    email = analyse(a)
    assert a.get(f"/api/inbox/{email['email_id']}").status_code == 200
    assert a.get("/api/items").status_code == 200
    assert a.get("/api/agent/digest").status_code == 200
    assert a.put("/api/agent/settings", json={"autonomy": "drafts"}).status_code == 200


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/api/admin/agents", None),
    ("PUT", "/api/admin/agents", {"paused": True, "reason": "x"}),
    ("POST", "/api/benchmark/run", {"mode": "rules", "sample_size": 2}),
])
def test_an_owner_is_refused_admin_routes(env, method, path, body):
    user = sign_in(env, "plain-owner@example.com")
    r = user.request(method, path, json=body)
    assert r.status_code == 403, (path, r.text)
    assert "admin" in r.text.lower() or "forbidden" in r.text.lower() or "permission" in r.text.lower()


def test_an_admin_reads_every_audit_record_and_an_owner_only_their_own(env):
    a = sign_in(env, "audited-a@example.com")
    analyse(a)
    admin = sign_in(env, ADMIN)
    assert admin.get("/api/auth/me").json()["user"]["role"] == "admin"
    everyone = admin.get("/api/audit?everyone=true&limit=200").json()
    own = admin.get("/api/audit?limit=200").json()
    assert everyone["total"] > own["total"]  # the admin sees the other user's records too
    # the owner asking for everyone gets only their own
    assert a.get("/api/audit?everyone=true&limit=200").json()["total"] == a.get("/api/audit?limit=200").json()["total"]
    assert admin.get("/api/admin/agents").status_code == 200


def test_cross_user_access_to_new_routes_is_404(env):
    from database import connection
    from database.models import OwnerItem

    a = sign_in(env, "cross-a@example.com")
    b = sign_in(env, "cross-b@example.com")
    a_id = a.get("/api/auth/me").json()["user"]["id"]

    async def add_item():
        async with connection.session_factory()() as s:
            s.add(OwnerItem(id="c" * 32, user_id=a_id, kind="event", title="A's meeting", step_id="s" * 32))
            await s.commit()

    env.first.portal.call(add_item)
    assert [i["title"] for i in a.get("/api/items").json()["items"]] == ["A's meeting"]
    assert b.get("/api/items").json()["items"] == []
    for method in ("PUT", "DELETE"):
        assert b.request(method, "/api/items/" + "c" * 32, json={"status": "done"}).status_code == 404
    assert b.get("/api/items/" + "c" * 32 + "/ics").status_code == 404
    assert all(x["subject"] != "A's meeting" for x in b.get("/api/agent/digest").json()["entries"])


def test_new_routes_refuse_anonymous_requests(env):
    c = browser(env)
    for method, path in [("GET", "/api/items"), ("PUT", "/api/items/x"), ("DELETE", "/api/items/x"),
                         ("GET", "/api/items/x/ics"), ("GET", "/api/review/r2_drafts"),
                         ("PUT", "/api/review/r2_drafts/x"), ("POST", "/api/review/r3_summaries/from-my-digest"),
                         ("GET", "/api/agent/digest")]:
        assert c.request(method, path, json={}).status_code == 401, (method, path)


def test_changes_without_the_csrf_token_are_refused(env):
    a = sign_in(env, "csrf-owner@example.com")
    del a.headers["X-CSRF-Token"]
    assert a.put("/api/items/x", json={"status": "done"}).status_code == 403
    assert a.put("/api/review/r2_drafts/x", json={"rating": "yes"}).status_code == 403


def test_rate_limits_answer_429_with_retry_after(env, monkeypatch):
    from api import verify as verify_api
    from api.verify import RateLimiter

    monkeypatch.setattr(verify_api, "limiter", RateLimiter(2))
    a = sign_in(env, "busy@example.com")
    codes = [a.post("/api/verify", json={"text": f"Claim number {i} about the RBI and UPI limits."}).status_code
             for i in range(3)]
    assert codes[:2] != [429, 429] and codes[2] == 429
    last = a.post("/api/verify", json={"text": "One more claim about the RBI and UPI limits."})
    assert last.status_code == 429 and int(last.headers["Retry-After"]) > 0
    # another user has their own budget
    assert sign_in(env, "calm@example.com").post("/api/verify", json={"text": "A calm claim about RBI rules."}).status_code != 429


@pytest.mark.parametrize("method, path, body", [
    ("POST", "/api/verify", {"text": ""}),
    ("POST", "/api/verify", {"text": "x" * 100_000}),
    ("PUT", "/api/items/x", {"status": "finished"}),
    ("PUT", "/api/agent/settings", {"autonomy": "everything"}),
    ("GET", "/api/agent/digest?hours=-1", None),
    ("GET", "/api/audit?limit=100000", None),
])
def test_invalid_input_is_422_with_a_plain_message(env, method, path, body):
    a = sign_in(env, "validator@example.com")
    r = a.request(method, path, json=body)
    assert r.status_code == 422, (path, r.status_code, r.text[:200])
    assert "Traceback" not in r.text and "File \"" not in r.text


def test_an_unexpected_error_is_a_plain_500(env, monkeypatch):
    from services import digest

    async def boom(*a, **k):
        raise RuntimeError("internal detail db-password-1234 /srv/app/secret.py")

    monkeypatch.setattr(digest, "for_user", boom)
    c = sign_in(env, "crash@example.com", client=browser(env, raise_server_exceptions=False))
    r = c.get("/api/agent/digest")
    assert r.status_code == 500
    assert "db-password-1234" not in r.text and "secret.py" not in r.text and "Traceback" not in r.text


def test_no_secret_reaches_a_response_or_a_log_line(env):
    lines: list[str] = []
    sink = logger.add(lambda m: lines.append(str(m)), level="DEBUG")
    try:
        a = sign_in(env, "leak-check@example.com")
        cookie = next(v for k, v in a.cookies.items() if "session" in k.lower())
        bodies = [a.get(p).text for p in ("/api/auth/me", "/api/agent/settings", "/api/mail/status", "/api/items",
                                          "/api/agent/digest", "/api/account/extension-tokens", "/api/config")]
        made = a.post("/api/account/extension-tokens", json={"label": "laptop"})
        token = made.json().get("token") if made.status_code in (200, 201) else None
        bodies.append(a.get("/api/account/extension-tokens").text)  # listed later: never the token again
    finally:
        logger.remove(sink)
    secrets = [cookie, env.settings.SECRET_KEY, env.settings.APPROVAL_SECRET, env.settings.TOKEN_ENCRYPTION_KEY,
               env.settings.GOOGLE_CLIENT_SECRET]
    for s in secrets:
        assert all(s not in b for b in bodies), "a secret appeared in a response"
        assert all(s not in line for line in lines), "a secret appeared in the log"
    if token:
        assert token not in bodies[-1] and all(token not in line for line in lines)
