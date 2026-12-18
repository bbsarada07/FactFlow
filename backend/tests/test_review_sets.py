"""Owner review of evaluation sets (R2.4 reply drafts, R3.4 digest summaries).

Ratings belong to the signed-in reviewer; results are computed only from stored ratings. A set made from the
owner's own mail is visible only to the owner, the reviewers they named and admins.
"""
import json

import pytest

from test_mail_actions import TEAM, deliver, learn_contact, raw_mail


@pytest.fixture
def gm(mail_env):
    from test_mail_agent import connect, sync

    connect(mail_env)
    sync(mail_env, mode="rules")
    return mail_env


def _as(env, uid: str, email: str, role: str = "user"):
    """Make the following requests as another signed-in person."""
    import main
    from services import auth

    user = auth.CurrentUser(id=uid, email=email, name=None, role=role, via="session", session_id=None, csrf_token="t")

    async def who():
        from database import connection
        from database.models import User

        async with connection.session_factory()() as s:
            if await s.get(User, uid) is None:
                s.add(User(id=uid, google_sub=f"sub-{uid}", email=email, role=role))
                await s.commit()
        return user

    for dep in (auth.current_user, auth.session_user):
        main.app.dependency_overrides[dep] = who


@pytest.fixture
def drafts_file(tmp_path, monkeypatch):
    from api import review

    monkeypatch.setattr(review, "EVAL_DIR", tmp_path)
    items = [{"id": f"e{i}", "subject": f"S{i}", "from": "a@b.example", "email_text": "Hi", "draft": "Thanks!",
              "waiting_for_owner": True} for i in range(4)]
    (tmp_path / "r2_drafts.json").write_text(json.dumps({"source": "test", "items": items}), encoding="utf-8")
    return items


def test_unknown_or_missing_sets_are_404(gm, tmp_path, monkeypatch):
    from api import review

    monkeypatch.setattr(review, "EVAL_DIR", tmp_path)
    assert gm.client.get("/api/review/nope").status_code == 404
    assert gm.client.get("/api/review/r2_drafts").status_code == 404


def test_usable_share_comes_only_from_stored_ratings(gm, drafts_file):
    first = gm.client.get("/api/review/r2_drafts").json()
    assert first["results"]["reviewers"] == [] and first["results"]["complete"] is False
    for i, rating in enumerate(["yes", "yes", "yes", "no"]):
        assert gm.client.put(f"/api/review/r2_drafts/e{i}", json={"rating": rating}).status_code == 200
    gm.client.put("/api/review/r2_drafts/e3", json={"rating": "yes", "note": "fine after all"})  # changing a rating
    res = gm.client.get("/api/review/r2_drafts").json()
    assert res["results"]["complete"] is True
    assert res["results"]["reviewers"][0]["usable_pct"] == 100.0
    assert res["mine"]["e3"] == {"rating": "yes", "note": "fine after all"}


def test_ratings_are_validated(gm, drafts_file):
    assert gm.client.put("/api/review/r2_drafts/e0", json={"rating": "maybe"}).status_code == 422
    assert gm.client.put("/api/review/r2_drafts/e0", json={"rating": "yes", "note": "x" * 501}).status_code == 422
    assert gm.client.put("/api/review/r2_drafts/not-an-item", json={"rating": "yes"}).status_code == 404


def test_r3_set_from_my_digest_is_private_to_owner_and_named_reviewers(gm):
    learn_contact(gm, TEAM)
    deliver(gm, raw_mail(TEAM, "Team lunch", "Team lunch is on Friday at 1pm in the cafeteria."))
    made = gm.client.post("/api/review/r3_summaries/from-my-digest", json={"reviewers": ["Reviewer@Team.example"]})
    assert made.status_code == 200, made.text
    assert made.json()["items"] >= 1 and "reviewer@team.example" in made.json()["reviewers"]
    item = gm.client.get("/api/review/r3_summaries").json()["items"][0]
    assert item["summary"] and item["email_text"]
    gm.client.put(f"/api/review/r3_summaries/{item['id']}", json={"rating": "yes"})

    _as(gm, "r" * 32, "reviewer@team.example")  # the named reviewer can open and rate it
    assert gm.client.get("/api/review/r3_summaries").status_code == 200
    assert gm.client.put(f"/api/review/r3_summaries/{item['id']}", json={"rating": "yes"}).status_code == 200
    res = gm.client.get("/api/review/r3_summaries").json()["results"]
    assert res["accurate_by_two_reviewers"] == 1  # two different accounts said yes

    _as(gm, "s" * 32, "stranger@else.example")  # anyone else: as if it did not exist
    assert gm.client.get("/api/review/r3_summaries").status_code == 404
    assert gm.client.put(f"/api/review/r3_summaries/{item['id']}", json={"rating": "no"}).status_code == 404
    # and they cannot take the set over
    assert gm.client.post("/api/review/r3_summaries/from-my-digest", json={}).status_code in (409,)


def test_from_my_digest_needs_summaries_and_valid_reviewers(gm):
    assert gm.client.post("/api/review/r3_summaries/from-my-digest", json={}).status_code == 409  # nothing yet
    bad = gm.client.post("/api/review/r3_summaries/from-my-digest", json={"reviewers": ["not-an-email"]})
    assert bad.status_code == 422
    many = gm.client.post("/api/review/r3_summaries/from-my-digest", json={"reviewers": [f"r{i}@x.example" for i in range(4)]})
    assert many.status_code == 422


def test_r2_set_from_my_mail_takes_the_drafts_my_agent_wrote(gm, drafts_file):
    from test_mail_actions import STRANGER

    assert gm.client.post("/api/review/r2_drafts/from-my-mail", json={}).status_code == 409  # no drafts yet
    learn_contact(gm, TEAM)
    deliver(gm, raw_mail(TEAM, "Quick question", "Can you send me the meeting notes from Monday? Please reply."))
    deliver(gm, raw_mail(STRANGER, "Hello", "Could you tell me when the office opens? Please reply."))
    made = gm.client.post("/api/review/r2_drafts/from-my-mail", json={})
    assert made.status_code == 200, made.text
    data = gm.client.get("/api/review/r2_drafts").json()
    assert data["owner"] is True and data["source"].startswith("reply drafts written by the owner's own agent")
    assert data["items"] and all(i["draft"] and i["email_text"] for i in data["items"])
    assert {i["id"] for i in data["items"]}.isdisjoint({f"e{n}" for n in range(4)})  # replaces the file set
