"""/api/review: human review of evaluation sets (R2.4 reply drafts, R3.4 digest summaries).

An evaluation set is a JSON file in data/evaluation/ written by a script from a real run (scripts/run_r2_workflow.py,
scripts/build_digest_eval.py). Reviewers are signed-in FactFlow accounts: each rating is stored against the
reviewer's own account, so "two reviewers" means two different people signed in, and nobody can rate as someone
else. Results are computed from the stored ratings only; nothing is estimated.
"""
import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select

from config import BASE_DIR
from database import connection
from database.models import ReviewRating, ReviewSet
from services import auth, shield_runtime
from services.auth import CurrentUser

router = APIRouter(prefix="/api/review", tags=["review"])
EVAL_DIR = BASE_DIR / "data" / "evaluation"
SETS = {
    "r2_drafts": {"question": "Is this reply usable as it is (or with a trivial edit)?", "yes": "Usable", "no": "Not usable",
                  "target_pct": 95},
    "r3_summaries": {"question": "Is this summary accurate for the email?", "yes": "Accurate", "no": "Not accurate",
                     "target_items": 18, "reviewers_needed": 2},
}


class Rating(BaseModel):
    rating: Literal["yes", "no"]
    note: str = Field(default="", max_length=500)


R3_ITEMS = 20
R2_ITEMS = 50
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class FromDigest(BaseModel):
    reviewers: list[str] = Field(default_factory=list, max_length=3)
    hours: int = Field(default=168, ge=1, le=168)

    @field_validator("reviewers")
    @classmethod
    def _emails(cls, v: list[str]) -> list[str]:
        bad = [x for x in v if len(x) > 254 or not EMAIL.fullmatch(x.strip())]
        if bad:
            raise ValueError("each reviewer must be an email address")
        return [x.strip().lower() for x in v]


def _may_open(row: ReviewSet, user: CurrentUser) -> bool:
    return row.owner_id == user.id or user.email.lower() in (row.reviewers or []) or user.is_admin


async def _load(set_name: str, user: CurrentUser) -> dict:
    """A set the owner made from their own mail (database), else the file a script wrote from benchmark data.
    A database set is visible only to its owner, the reviewers they named and admins; to anyone else it is a 404."""
    if set_name not in SETS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown review set")
    async with connection.session_factory()() as s:
        row = await s.get(ReviewSet, set_name)
    if row is not None:
        if not _may_open(row, user):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This evaluation set has not been generated yet")
        return {"source": row.source, "generated_at": row.generated_at.isoformat() if row.generated_at else None,
                "items": row.items, "owner": row.owner_id == user.id, "reviewers": row.reviewers}
    path: Path = EVAL_DIR / f"{set_name}.json"
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This evaluation set has not been generated yet")
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(set_name: str, item_ids: list[str], ratings: list[ReviewRating]) -> dict:
    by_reviewer: dict[str, dict[str, str]] = {}
    for r in ratings:
        by_reviewer.setdefault(r.reviewer_email, {})[r.item_id] = r.rating
    reviewers = [{"reviewer": who, "rated": len(v), "yes": sum(1 for x in v.values() if x == "yes")}
                 for who, v in sorted(by_reviewer.items())]
    out = {"items": len(item_ids), "reviewers": reviewers}
    if set_name == "r2_drafts":
        # The owner's verdict: the share of drafts the reviewer rated usable (each reviewer reported separately).
        for r in reviewers:
            r["usable_pct"] = round(100 * r["yes"] / r["rated"], 1) if r["rated"] else None
        out["complete"] = any(r["rated"] == len(item_ids) for r in reviewers)
    else:
        both = [i for i in item_ids if sum(1 for v in by_reviewer.values() if v.get(i) == "yes") >= 2]
        fully = [who for who, v in by_reviewer.items() if len(v) == len(item_ids)]
        out["accurate_by_two_reviewers"] = len(both)
        out["complete"] = len(fully) >= 2
    return out


@router.get("/{set_name}")
async def review_set(set_name: str, user: CurrentUser = Depends(auth.current_user)):
    data = await _load(set_name, user)
    ids = [it["id"] for it in data["items"]]
    async with connection.session_factory()() as s:
        ratings = (await s.scalars(select(ReviewRating).where(ReviewRating.set_name == set_name))).all()
    mine = {r.item_id: {"rating": r.rating, "note": r.note} for r in ratings if r.reviewer_id == user.id}
    return {"set": set_name, **SETS[set_name], "source": data.get("source"), "generated_at": data.get("generated_at"),
            "items": data["items"], "mine": mine, "results": summarize(set_name, ids, ratings),
            "owner": data.get("owner", False), "reviewers": data.get("reviewers")}


@router.put("/{set_name}/{item_id}")
async def rate(set_name: str, item_id: str, body: Rating, user: CurrentUser = Depends(auth.session_user)):
    data = await _load(set_name, user)
    if item_id not in {it["id"] for it in data["items"]}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown item")
    async with connection.session_factory()() as s:
        row = await s.scalar(select(ReviewRating).where(ReviewRating.set_name == set_name, ReviewRating.item_id == item_id,
                                                        ReviewRating.reviewer_id == user.id))
        if row is None:
            row = ReviewRating(set_name=set_name, item_id=item_id, reviewer_id=user.id, reviewer_email=user.email)
            s.add(row)
        row.rating, row.note = body.rating, body.note
        await s.commit()
    await shield_runtime.audit().append(user.actor, "review_rating", {"set": set_name, "item_id": item_id,
                                                                     "rating": body.rating}, user_id=user.id)
    return {"ok": True}


async def _save_set(name: str, user: CurrentUser, items: list[dict], source: str, reviewers: list[str]) -> dict:
    """Store a set made from the owner's own mail. Replaces an earlier one only for its owner (its ratings go too)."""
    from database.models import utcnow

    async with connection.session_factory()() as s:
        row = await s.get(ReviewSet, name)
        if row is not None and row.owner_id != user.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Another account already owns this evaluation set")
        if row is None:
            row = ReviewSet(name=name, owner_id=user.id)
            s.add(row)
        else:
            await s.execute(delete(ReviewRating).where(ReviewRating.set_name == name))
        row.reviewers = sorted({str(r).lower() for r in reviewers} | {user.email.lower()})
        row.source, row.items, row.generated_at = source, items, utcnow()
        await s.commit()
        who = row.reviewers
    await shield_runtime.audit().append(user.actor, "review_set_created", {
        "set": name, "items": len(items), "reviewers": len(reviewers)}, user_id=user.id)
    return {"set": name, "items": len(items), "reviewers": who}


@router.post("/r3_summaries/from-my-digest")
async def r3_from_my_digest(body: FromDigest, user: CurrentUser = Depends(auth.session_user)):
    """Make the R3 set from the caller's own digest: the latest 20 emails the AI reader summarised, with the email's
    visible text so a reviewer can judge the summary. Use a test Gmail account: the reviewers named here see these
    emails. Replaces an earlier set only for its owner; ratings of a replaced set are removed with it."""
    from database.models import Email
    from services import digest

    d = await digest.for_user(user.id, body.hours)
    picked = [x for x in d["entries"] if x["summary_source"] == "ai_reader"]
    picked.sort(key=lambda x: x["received_at"] or "", reverse=True)
    picked = picked[:R3_ITEMS]
    if not picked:
        raise HTTPException(status.HTTP_409_CONFLICT, "No email in this period has an AI summary yet")
    items = []
    async with connection.session_factory()() as s:
        for x in picked:
            e = await s.get(Email, x["email_id"])
            visible = ((e.verdict or {}).get("visible_vs_raw") or {}).get("visible_text") if e else ""
            items.append({"id": x["email_id"], "subject": x["subject"], "from": x["from"],
                          "email_text": digest.plain(visible, 3000), "summary": x["summary"],
                          "phishing_score": x["phishing_score"], "claims": x["claims"]})
    source = (f"the owner's own digest ({d['unread_filter']} unread filter), {len(items)} emails with an AI summary, "
              f"last {body.hours} h")
    return await _save_set("r3_summaries", user, items, source, body.reviewers)


@router.post("/r2_drafts/from-my-mail")
async def r2_from_my_mail(body: FromDigest, user: CurrentUser = Depends(auth.session_user)):
    """Make the R2 set from the reply drafts the caller's own agent wrote (latest 50, any status), each with the
    email's visible text. Replaces the benchmark-file set for the owner and the reviewers they name."""
    from datetime import datetime, timedelta, timezone

    from database.models import Email, MailTask
    from services import digest

    since = datetime.now(timezone.utc) - timedelta(hours=body.hours)
    items = []
    async with connection.session_factory()() as s:
        tasks = (await s.scalars(select(MailTask).where(MailTask.user_id == user.id, MailTask.created_at >= since)
                                 .order_by(MailTask.created_at.desc()).limit(500))).all()
        for t in tasks:
            for st in t.steps or []:
                draft = (st.get("result") or {}).get("draft")
                if st.get("task") not in ("send_reply", "send_file") or not draft or len(items) >= R2_ITEMS:
                    continue
                e = await s.get(Email, t.email_id) if t.email_id else None
                visible = ((e.verdict or {}).get("visible_vs_raw") or {}).get("visible_text") if e else ""
                items.append({"id": st["id"], "subject": digest.plain(e.subject if e else "", 200),
                              "from": digest.plain(e.from_addr if e else "", 200),
                              "email_text": digest.plain(visible, 3000), "draft": draft[:4000],
                              "waiting_for_owner": st.get("status") == "awaiting_approval", "status": st.get("status")})
    if not items:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your agent has not drafted a reply in this period yet")
    source = f"reply drafts written by the owner's own agent, last {body.hours} h ({len(items)} drafts)"
    return await _save_set("r2_drafts", user, items, source, body.reviewers)
