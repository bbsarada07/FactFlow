"""The fact-checked daily digest (R3): one entry per unread email since the last digest.

Each entry has the email's summary (from the quarantined reader; the subject when the AI reader did not run, and the
entry says so), a phishing score 0-100 with the reasons behind it, the claims in the email with their fact-check
verdict and sources, and links to the email in Gmail and to FactFlow's report. Everything comes from verdicts the
pipeline already stored; building a digest makes no model call. The same digest is shown in the web app
(GET /api/digest) and mailed to the owner's own inbox once a day (mail_agent.maybe_send_digest).

Email content is untrusted. Summaries and subjects are shown as plain text; the mailed digest also drops any link
or address that came from an email, so the only links in it point to Gmail and to FactFlow.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from loguru import logger
from sqlalchemy import select

from config import settings
from database import connection
from database.models import Claim, Email, Source
from shield.textnorm import strip_invisible

MAX_ENTRIES = 50
MAX_CLAIMS = 3
MAX_SOURCES = 3
_LINK = re.compile(r"(https?://|www\.)\S+|\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.IGNORECASE)


def gmail_url(message_id: str | None) -> str | None:
    return f"https://mail.google.com/mail/u/0/#all/{message_id}" if message_id else None


def report_url(email_id: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/shield/report/{email_id}"


def plain(text: str | None, limit: int = 400) -> str:
    """Untrusted text for display: invisible characters removed, whitespace collapsed, clipped."""
    return " ".join(strip_invisible(text or "").split())[:limit]


def no_links(text: str) -> str:
    return _LINK.sub("[link removed]", text)


def _claim_link(c: Claim, owner_id: str) -> str | None:
    """A verdict page the owner can open: their own claim, or one that is public."""
    viewable = c.user_id == owner_id or c.shared_at is not None or (c.is_seed and c.user_id is None)  # = api/registry
    if not c.slug or not viewable:
        return None
    return f"{settings.FRONTEND_URL.rstrip('/')}/v/{c.slug}"


async def _claims(s, items: list[dict], owner_id: str) -> list[dict]:
    out = []
    for item in items[:MAX_CLAIMS]:
        entry = {"claim": plain(item.get("claim"), 300), "verdict": item.get("verdict") or "UNVERIFIED",
                 "credibility": item.get("credibility"), "hidden": bool(item.get("hidden")), "link": None, "sources": []}
        cid = item.get("autopsy_id")
        claim = await s.get(Claim, cid) if cid else None
        if claim is not None:
            entry["link"] = _claim_link(claim, owner_id)
            rows = (await s.scalars(select(Source).where(Source.claim_id == claim.id)
                                    .order_by(Source.tier, Source.credibility.desc()).limit(MAX_SOURCES))).all()
            entry["sources"] = [{"name": plain(r.name, 120), "url": r.url, "stance": r.stance, "tier": r.tier} for r in rows]
        out.append(entry)
    return out


def _entry(e: Email) -> dict:
    v = e.verdict or {}
    overall = v.get("overall") or {}
    notes = v.get("reader_notes") or {}
    summary = plain(notes.get("summary"))
    return {
        "email_id": e.id, "subject": plain(e.subject, 200) or "(no subject)", "from": plain(e.from_addr, 200),
        "received_at": e.created_at.isoformat() if e.created_at else None,
        "summary": summary or plain(e.subject, 200), "summary_source": "ai_reader" if summary else "subject_only",
        "phishing_score": int(overall.get("score") or 0), "label": overall.get("label") or e.label,
        "reasons": [plain(r, 200) for r in (overall.get("reasons") or [])[:3]],
        "gmail_url": gmail_url(e.provider_message_id) if e.provider == "gmail" else None,
        "report_url": report_url(e.id), "quarantined": bool(e.quarantined),
    }


async def build(user_id: str, since: datetime, unread: set[str] | None) -> dict:
    """Digest of the owner's emails analysed since `since`. `unread` = Gmail ids still unread (None: not known,
    every email since `since` is included and the digest says so)."""
    async with connection.session_factory()() as s:
        rows = (await s.scalars(select(Email).where(Email.user_id == user_id, Email.created_at >= since,
                                                    Email.status == "complete")
                                .order_by(Email.created_at.desc()).limit(MAX_ENTRIES * 2))).all()
        if unread is not None:
            rows = [e for e in rows if e.provider == "gmail" and e.provider_message_id in unread]
        rows = rows[:MAX_ENTRIES]
        entries = []
        for e in rows:
            entry = _entry(e)
            entry["claims"] = await _claims(s, ((e.verdict or {}).get("components") or {}).get("claims", {}).get("items") or [],
                                            user_id)
            entries.append(entry)
    entries.sort(key=lambda x: -x["phishing_score"])  # the riskiest first
    return {"since": since.isoformat(), "generated_at": datetime.now(timezone.utc).isoformat(),
            "unread_filter": "gmail" if unread is not None else "not_available", "count": len(entries),
            "entries": entries,
            "counts": {"dangerous": sum(1 for x in entries if x["label"] == "DANGEROUS"),
                       "suspicious": sum(1 for x in entries if x["label"] == "SUSPICIOUS"),
                       "claims_checked": sum(len(x["claims"]) for x in entries)}}


async def for_user(user_id: str, hours: int = 24) -> dict:
    """The digest the owner sees: unread Gmail messages when Gmail is their inbox, otherwise every email analysed."""
    from services import mail_agent

    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    unread = None
    name, provider = await mail_agent.active_provider(user_id)
    if name == "gmail" and provider is not None and hasattr(provider, "unread_ids"):
        try:
            unread = await provider.unread_ids(since)
        except Exception as exc:  # noqa: BLE001 - the digest still works, unfiltered, and says so
            logger.info(f"digest: could not read unread ids ({type(exc).__name__})")
    return await build(user_id, since, unread)


def as_text(d: dict) -> str:
    """The mailed digest: plain text, riskiest first; links only to Gmail and FactFlow."""
    lines = [f"Your FactFlow digest: {d['count']} unread email(s)"
             + (" since yesterday" if d["unread_filter"] == "gmail" else " analysed since yesterday") + ".", ""]
    for x in d["entries"]:
        lines.append(f"[{x['phishing_score']}/100 {x['label']}] {no_links(x['subject'])}")
        lines.append(f"  From: {no_links(x['from'])}")
        lines.append(f"  {no_links(x['summary'])}")
        if x["reasons"] and x["phishing_score"] >= 30:
            lines.append(f"  Why: {no_links('; '.join(x['reasons']))}")
        for c in x["claims"]:
            src = ", ".join(s["name"] for s in c["sources"]) or "no sources found"
            lines.append(f"  Claim: {no_links(c['claim'])} -> {c['verdict']} ({src})" + (f" {c['link']}" if c["link"] else ""))
        lines += [f"  Report: {x['report_url']}"] + ([f"  Open in Gmail: {x['gmail_url']}"] if x["gmail_url"] else []) + [""]
    lines.append(f"Full digest: {settings.FRONTEND_URL.rstrip('/')}/shield/digest")
    return "\n".join(lines)
