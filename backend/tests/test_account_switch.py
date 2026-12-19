"""Several accounts in one browser: add one without signing out, switch, and sign out to the next account."""
import pytest
from fastapi.testclient import TestClient

from services import auth, google_login

pytestmark = pytest.mark.real_auth


def _sign_in(client, monkeypatch, sub, email, name):
    async def fake_verify(_token):
        return google_login.GoogleIdentity(sub=sub, email=email, name=name, picture=None), "google.com"

    monkeypatch.setattr("services.firebase_login.verify", fake_verify)
    r = client.post("/api/auth/firebase", json={"id_token": "x" * 40})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def test_add_switch_and_sign_out_to_next(monkeypatch):
    import main

    with TestClient(main.app) as client:
        _sign_in(client, monkeypatch, "firebase:aaa", "asha@example.com", "Asha")
        csrf = _sign_in(client, monkeypatch, "firebase:bbb", "ravi@example.com", "Ravi")

        me = client.get("/api/auth/me").json()["user"]
        assert me["email"] == "ravi@example.com"
        listed = client.get("/api/auth/accounts").json()["accounts"]
        assert [a["email"] for a in listed] == ["ravi@example.com", "asha@example.com"]
        assert all("token" not in a for a in listed)

        asha_id = listed[1]["id"]
        r = client.post("/api/auth/switch", json={"user_id": asha_id}, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200, r.text
        csrf = r.json()["csrf_token"]
        assert client.get("/api/auth/me").json()["user"]["email"] == "asha@example.com"
        assert [a["email"] for a in client.get("/api/auth/accounts").json()["accounts"]] == ["asha@example.com", "ravi@example.com"]

        r = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        assert r.json()["switched_to"]["email"] == "ravi@example.com"
        assert client.get("/api/auth/me").json()["user"]["email"] == "ravi@example.com"
        assert len(client.get("/api/auth/accounts").json()["accounts"]) == 1


def test_switch_needs_csrf_and_a_signed_in_account(monkeypatch):
    import main

    with TestClient(main.app) as client:
        csrf = _sign_in(client, monkeypatch, "firebase:ccc", "lata@example.com", "Lata")
        assert client.post("/api/auth/switch", json={"user_id": "someone"}).status_code == 403
        r = client.post("/api/auth/switch", json={"user_id": "not-signed-in-here"}, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 404


def test_forged_accounts_cookie_is_ignored(monkeypatch):
    import main

    with TestClient(main.app) as client:
        _sign_in(client, monkeypatch, "firebase:ddd", "mohan@example.com", "Mohan")
        client.cookies.set(auth.ACCOUNTS_COOKIE, "forged" * 6 + "," + "a" * 43)
        assert [a["email"] for a in client.get("/api/auth/accounts").json()["accounts"]] == ["mohan@example.com"]
