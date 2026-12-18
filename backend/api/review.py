"""/api/review: human review of evaluation sets (R2.4 reply drafts, R3.4 digest summaries).

An evaluation set is a JSON file in data/evaluation/ written by a script from a real run (scripts/run_r2_workflow.py,
scripts/build_digest_eval.py). Reviewers are signed-in FactFlow accounts: each rating is stored against the
reviewer's own account, so "two reviewers" means two different people signed in, and nobody can rate as someone
else. Results are computed from the stored ratings only; nothing is estimated.
"""
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from config import BASE_DIR
from database import connection
from database.models import ReviewRating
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


def _load(set_name: str) -> dict:
    if set_name not in SETS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown review set")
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
    data = _load(set_name)
    ids = [it["id"] for it in data["items"]]
    async with connection.session_factory()() as s:
        ratings = (await s.scalars(select(ReviewRating).where(ReviewRating.set_name == set_name))).all()
    mine = {r.item_id: {"rating": r.rating, "note": r.note} for r in ratings if r.reviewer_id == user.id}
    return {"set": set_name, **SETS[set_name], "source": data.get("source"), "generated_at": data.get("generated_at"),
            "items": data["items"], "mine": mine, "results": summarize(set_name, ids, ratings)}


@router.put("/{set_name}/{item_id}")
async def rate(set_name: str, item_id: str, body: Rating, user: CurrentUser = Depends(auth.session_user)):
    data = _load(set_name)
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
