"""Firebase sign-in (real signature checks against a fake Google) and one-time email codes."""
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from google.auth import crypt, jwt

from tests.test_accounts import browser, env, sign_in  # noqa: F401 - env is a fixture

pytestmark = pytest.mark.real_auth
PROJECT = "factflow-test"


def _key_and_cert():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "securetoken")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                            serialization.NoEncryption())
    return pem, cert.public_bytes(serialization.Encoding.PEM).decode()


KEY, CERT = _key_and_cert()
OTHER_KEY, _ = _key_and_cert()


def token(email="asha@example.com", provider="password", uid="uid-1", google=None, key=KEY, **changes) -> str:
    now = int(time.time())
    identities = {"email": [email], **({"google.com": [google]} if google else {})}
    claims = {"iss": f"https://securetoken.google.com/{PROJECT}", "aud": PROJECT, "sub": uid, "iat": now - 5,
              "exp": now + 3600, "email": email, "email_verified": True,
              "firebase": {"sign_in_provider": provider, "identities": identities}, **changes}
    return jwt.encode(crypt.RSASigner.from_string(key, key_id="k1"), claims).decode()


@pytest.fixture
def fb(env, monkeypatch):  # noqa: F811
    from services import firebase_login

    monkeypatch.setattr(env.settings, "FIREBASE_PROJECT_ID", PROJECT)
    monkeypatch.setattr(firebase_login, "_certs", {})
    monkeypatch.setattr(firebase_login, "HTTP_TRANSPORT", httpx.MockTransport(
        lambda r: httpx.Response(200, json={"k1": CERT}, headers={"cache-control": "public, max-age=3600"})))
    return env


def post(c, tok):
    return c.post("/api/auth/firebase", json={"id_token": tok})


def test_a_verified_firebase_token_starts_a_session(fb):
    c = browser(fb)
    r = post(c, token())
    assert r.status_code == 200, r.text
    assert any(x.startswith("ff_session=") and "HttpOnly" in x for x in r.headers.get_list("set-cookie"))
    me = c.get("/api/auth/me").json()
    assert me["user"]["email"] == "asha@example.com" and me["csrf_token"] == r.json()["csrf_token"]


@pytest.mark.parametrize("bad, status", [
    ({"key": OTHER_KEY}, 401), ({"aud": "another-project"}, 401), ({"iss": "https://securetoken.google.com/x"}, 401),
    ({"exp": int(time.time()) - 600, "iat": int(time.time()) - 4000}, 401), ({"provider": "anonymous"}, 401),
    ({"email_verified": False}, 403), ({"email": ""}, 403), ({"uid": ""}, 401),
])
def test_forged_expired_foreign_or_unverified_tokens_are_refused(fb, bad, status):
    c = browser(fb)
    assert post(c, token(**bad)).status_code == status
    assert c.get("/api/auth/me").status_code == 401


def test_an_unsigned_token_is_refused(fb):
    import base64
    import json

    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    body = token().split(".")[1]
    assert post(browser(fb), f"{part({'alg': 'none', 'kid': 'k1'})}.{body}.").status_code == 401


def test_the_invite_list_applies(fb, monkeypatch):
    monkeypatch.setattr(fb.settings, "ALLOWED_EMAILS", "someone@example.com")
    r = post(browser(fb), token())
    assert r.status_code == 403 and r.json()["detail"]["code"] == "not_allowed"


def test_every_way_of_signing_in_opens_the_same_account(fb):
    direct = sign_in(fb, "asha@example.com", sub="g-77").get("/api/auth/me").json()["user"]["id"]
    for tok in (token(provider="google.com", google="g-77"), token(provider="password", uid="uid-9")):
        c = browser(fb)
        assert post(c, tok).json()["user"]["id"] == direct
    # A different Google account with the same address is still refused.
    assert post(browser(fb), token(provider="google.com", google="g-OTHER")).status_code == 409


def test_google_attaches_to_an_account_made_with_a_password(fb):
    first = post(browser(fb), token()).json()["user"]["id"]
    assert post(browser(fb), token(provider="google.com", google="g-5")).json()["user"]["id"] == first
    assert sign_in(fb, "asha@example.com", sub="g-5").get("/api/auth/me").json()["user"]["id"] == first


def test_firebase_is_off_without_a_project(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(env.settings, "FIREBASE_PROJECT_ID", "")
    assert post(browser(env), token()).status_code == 503


# ------------------------------------------------------------------------------------- emailed codes


@pytest.fixture
def mail(env, monkeypatch):  # noqa: F811
    from api import auth as auth_api
    from api.verify import RateLimiter
    from services import email_code

    sent = []
    monkeypatch.setattr(env.settings, "SMTP_USER", "flo@example.com")
    monkeypatch.setattr(env.settings, "SMTP_PASSWORD", "FAKE")
    monkeypatch.setattr(email_code, "_send", sent.append)
    monkeypatch.setattr(auth_api, "code_limiter", RateLimiter(5, window=3600))
    monkeypatch.setattr(auth_api, "code_total_limiter", RateLimiter(100, window=3600))
    env.sent = sent
    return env


def ask(env, c, email="asha@example.com") -> str:  # noqa: F811
    r = c.post("/api/auth/email-code", json={"email": email})
    assert r.status_code == 202, r.text
    return re.search(r"\b\d{6}\b", env.sent[-1].get_content()).group()


def check(c, code, email="asha@example.com"):
    return c.post("/api/auth/email-code/verify", json={"email": email, "code": code})


def test_a_code_signs_in_once(mail):
    c = browser(mail)
    code = ask(mail, c, "Asha@Example.com")
    assert mail.sent[-1]["To"] == "asha@example.com"
    r = check(c, code)
    assert r.status_code == 200 and c.get("/api/auth/me").json()["user"]["email"] == "asha@example.com"
    assert check(browser(mail), code).status_code == 401  # used up


def test_five_wrong_guesses_kill_the_code(mail):
    c = browser(mail)
    code = ask(mail, c)
    wrong = "000000" if code != "000000" else "111111"
    assert [check(c, wrong).status_code for _ in range(5)] == [401] * 5
    assert check(c, code).status_code == 401


def test_a_code_expires_and_belongs_to_one_address(mail, monkeypatch):
    from services import email_code

    c = browser(mail)
    code = ask(mail, c)
    assert check(c, code, "other@example.com").status_code == 401
    real = email_code.utcnow
    monkeypatch.setattr(email_code, "utcnow", lambda: real() + timedelta(minutes=11))
    assert check(c, code).status_code == 401


def test_codes_cannot_be_requested_in_a_burst_and_are_not_stored(mail):
    from database import connection
    from database.models import LoginCode

    c = browser(mail)
    code = ask(mail, c)
    assert c.post("/api/auth/email-code", json={"email": "asha@example.com"}).status_code == 429
    assert len(mail.sent) == 1

    async def row():
        async with connection.session_factory()() as s:
            return await s.get(LoginCode, "asha@example.com")

    assert code not in mail.first.portal.call(row).code_hash


@pytest.mark.parametrize("email", ["nope", "a@b", "a@example.com\nBcc: x@example.com", "a b@example.com"])
def test_bad_addresses_are_refused(mail, email):
    assert browser(mail).post("/api/auth/email-code", json={"email": email}).status_code == 422
    assert not mail.sent


def test_a_mail_failure_is_reported_and_can_be_retried(mail, monkeypatch):
    from services import email_code

    def down(_msg):
        raise OSError("no route")

    monkeypatch.setattr(email_code, "_send", down)
    c = browser(mail)
    assert c.post("/api/auth/email-code", json={"email": "asha@example.com"}).status_code == 502
    monkeypatch.setattr(email_code, "_send", mail.sent.append)
    assert check(c, ask(mail, c)).status_code == 200


def test_codes_are_off_without_a_mailbox(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(env.settings, "SMTP_USER", "")
    c = browser(env)
    assert c.post("/api/auth/email-code", json={"email": "asha@example.com"}).status_code == 503
    assert c.get("/api/auth/me").json()["email_code"] is False
