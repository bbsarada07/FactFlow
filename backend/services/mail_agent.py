"""Runs the mail agent (rules in shield/mail_agent.py): sync a provider, process each new message
through the state machine, gate every step with the policy engine, and resume tasks when a human
decides an approval.

Effects (Phase 3):
* notes on the task and flags on the email row (always);
* for a connected Gmail: replies, and files from My files, queued in services/mail_sender.py with an undo
  window and sent through the user's own Gmail; FactFlow labels, and quarantine (label + out of the inbox) for
  dangerous mail. Nothing is ever deleted.
* for the demo inbox: the same steps land in the simulated outbox instead.
A step that sends anything runs only when the policy engine allows it (P7-R / P7-F, set only by the
deterministic checks in _plan_reply) or after the user approved it.

Everything is per user: each user has their own Gmail connection, demo inbox, policy, rate limit, tasks,
approvals and outbox. Every function that reads or changes a task takes the owner's user_id and treats a task
owned by someone else exactly like one that does not exist.
"""
from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from dateutil import parser as dateparser

from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from agents import reply_writer
from agents.inbox_pipeline import InboxOptions, analyze
from config import BASE_DIR, settings
from database import connection
from database.models import (
    AgentAlert, Email, MailTask, OutgoingMail, OwnerItem, ShieldApproval, SimulatedOutbox, User, iso, utcnow,
)
from models.groq_client import LLMError
from services import agent_guard, files, gmail_account, mail_sender, runtime_settings, shield_runtime
from shield import mail_agent as rules
from shield import outgoing
from shield.providers.gmail import can_label, can_send

from shield.email_parser import EmailInputError, parse_input
from shield.mail_agent import Step
from shield.policy import P1_EXCEPTIONS, PolicyConfig, Signals, UserContext, decide
from shield.providers.base import MailProvider, ProviderAuthError, ProviderTemporaryError, RawMessageRef
from shield.providers.eml import EmlProvider
from shield.scan import PIPELINE_VERSION
from shield.schemas import Approval, PolicyDecision, UnifiedVerdict
from shield.textnorm import strip_invisible

ACTOR = "agent:mail"
CURSOR_OVERLAP = timedelta(minutes=2)
DEMO_DIR = BASE_DIR / "data" / "demo_emails"
_eml: dict[str, EmlProvider] = {}  # user_id -> that user's demo inbox (shared demo files + their own uploads)
_locks: dict[str, asyncio.Lock] = {}
_recent: dict[str, deque[float]] = {}  # user_id -> processing times in the last minute


class SyncReport(BaseModel):
    provider: str
    listed: int = 0
    new_tasks: list[str] = Field(default_factory=list)
    duplicates: int = 0
    deferred: int = 0
    failed: int = 0
    errors: list[str] = Field(default_factory=list)
    reconnect_required: bool = False


def eml_provider(user_id: str) -> EmlProvider:
    """This user's demo inbox: the shared demo .eml files plus only their own uploads."""
    if user_id not in _eml:
        _eml[user_id] = EmlProvider(DEMO_DIR)
    return _eml[user_id]


async def active_provider(user_id: str) -> tuple[str, MailProvider | None]:
    """(name, provider) for this user. 'auto' uses their Gmail when connected and their demo inbox otherwise."""
    choice = await runtime_settings.mail_provider(user_id)
    if choice in ("auto", "gmail"):
        gmail = await gmail_account.provider(user_id)
        if gmail is not None or choice == "gmail":
            return "gmail", gmail
        if (await gmail_account.status(user_id))["reconnect_required"]:
            return "gmail", None  # say "reconnect" rather than quietly reading the demo inbox
    return "eml", eml_provider(user_id)


def _rate_ok(user_id: str) -> bool:
    """Per-user, per-minute cap on messages processed (MAIL_AGENT_MAX_PER_MINUTE)."""
    now = time.monotonic()
    recent = _recent.setdefault(user_id, deque())
    while recent and now - recent[0] >= 60:
        recent.popleft()
    if len(recent) >= settings.MAIL_AGENT_MAX_PER_MINUTE:
        return False
    recent.append(now)
    return True


def _lock(task_id: str) -> asyncio.Lock:
    return _locks.setdefault(task_id, asyncio.Lock())


# ------------------------------------------------------------------------- persistence


async def _transition(task: MailTask, new: str, s, **payload) -> None:
    rules.check_transition(task.state, new)
    task.transitions = [*(task.transitions or []), {"state": new, "at": utcnow().isoformat()}]
    task.state = new
    await s.commit()
    await shield_runtime.audit().append(ACTOR, "task_state", {
        "email_id": task.email_id, "task_id": task.id, "state": new, "provider": task.provider, **payload},
        user_id=task.user_id)


def _steps(task: MailTask) -> list[Step]:
    return [Step.model_validate(x) for x in (task.steps or [])]


def _put_steps(task: MailTask, steps: list[Step]) -> None:
    task.steps = [x.model_dump(mode="json") for x in steps]


async def _verdict(s, email_id: str | None) -> UnifiedVerdict | None:
    row = await s.get(Email, email_id) if email_id else None
    return UnifiedVerdict.model_validate(row.verdict) if row is not None and row.verdict else None


# ---------------------------------------------------------------------------- policy


def _decide(step: Step, v: UnifiedVerdict, cfg: PolicyConfig, contacts: tuple[str, ...] = ()) -> PolicyDecision:
    # A reply goes to the sender of this email (never a Reply-To that differs, see _plan_reply): replying to who
    # wrote is the user's own intent, so that one address counts as user-authorised.
    sends = step.task in rules.SEND_TASKS
    user_values = (step.target,) if (step.requested_by == "user" or sends) and step.target else ()
    if step.task == "draft_reply":
        content = rules.draft_reply_text(v)
    elif sends:
        content = step.result.get("draft") or ""
    else:
        content = None
    ctx = UserContext(allowed_domains=cfg.allowed_domains, user_values=user_values, allowed_addresses=contacts,
                      auto_reply=sends and bool(step.result.get("auto_reply")),
                      auto_file=sends and bool(step.result.get("auto_file")))
    return decide(step.action, step.target, step.origin, v.overall.label, ctx,
                  mode=cfg.mode, signals=Signals.from_verdict(v), content=content)


def _reply_subject(subject: str) -> str:
    subject = (subject or "").strip()
    return subject if subject.lower().startswith("re:") else f"Re: {subject}" if subject else "Re: your message"


async def _gmail_labels(task: MailTask, add: list[str], remove: list[str] = ()) -> dict:
    """Apply FactFlow labels in the user's Gmail (best effort; never fails the task)."""
    if task.provider != "gmail":
        return {"labels": "demo inbox: nothing changed"}
    try:
        if not can_label(await gmail_account.scope(task.user_id)):
            return {"labels": "not applied: reconnect Gmail to let FactFlow label mail"}
        provider = await gmail_account.provider(task.user_id)
        ids = [await provider.label_id(name) for name in add]
        await provider.modify_labels(task.message_id, add=ids, remove=list(remove))
        return {"labels": add, "removed": list(remove)}
    except Exception as exc:  # noqa: BLE001 - labelling is a convenience; the verdict stands without it
        return {"labels": f"not applied ({type(exc).__name__})"}


IST = ZoneInfo("Asia/Kolkata")


def starts_at(when: str | None, reference: datetime | None = None) -> datetime | None:
    """The date and time an email's wording names ("Friday 3 pm", "21 Dec 2026 11am"), read in India time, or None
    when it names none. Only used to fill a calendar entry the owner already approved; the text itself is kept too."""
    text = strip_invisible(when or "").strip()
    if not text or not re.search(r"\d|monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today", text, re.I):
        return None
    ref = (reference or datetime.now(IST)).astimezone(IST).replace(hour=9, minute=0, second=0, microsecond=0)
    text = re.sub(r"\btomorrow\b", (ref + timedelta(days=1)).strftime("%d %b %Y"), text, flags=re.I)
    text = re.sub(r"\btoday\b", ref.strftime("%d %b %Y"), text, flags=re.I)
    try:
        when_dt = dateparser.parse(text, fuzzy=True, default=ref.replace(tzinfo=None), dayfirst=True)
    except (ValueError, OverflowError, TypeError):
        return None
    return when_dt.replace(tzinfo=IST) if when_dt.tzinfo is None else when_dt


def _proposed_items(step: Step, v: UnifiedVerdict) -> list[dict] | None:
    """What approving an owner-item proposal would add, shown on the approval card. Plain text from the reader."""
    if step.task not in rules.OWNER_ITEM_TASKS:
        return None
    notes = v.reader_notes
    if step.task == "propose_task":
        return [{"kind": "task", "title": strip_invisible(i.task)[:200], "when": strip_invisible(i.due or "")[:120]}
                for i in (notes.action_items if notes else [])[:10]]
    if notes and notes.meeting:
        m = notes.meeting
        return [{"kind": "event", "title": strip_invisible(m.title or (v.message.subject if v.message else "") or "Meeting")[:200],
                 "when": strip_invisible(m.when or "")[:120], "where": strip_invisible(m.where or "")[:200]}]
    return []


async def _add_owner_items(s, task: MailTask, step: Step, v: UnifiedVerdict, approved_by: str | None) -> list[dict]:
    """The owner approved it: add this email's action items (propose_task) or its meeting (propose_calendar_event)
    to their FactFlow tasks and calendar. Text comes from the quarantined reader and is stored as plain data."""
    notes = v.reader_notes
    received = None
    if v.message and v.message.date:
        with contextlib.suppress(ValueError, TypeError, IndexError):
            received = parsedate_to_datetime(str(v.message.date))
    rows: list[OwnerItem] = []
    if step.task == "propose_task":
        for item in (notes.action_items if notes else [])[:10]:
            rows.append(OwnerItem(user_id=task.user_id, kind="task", title=strip_invisible(item.task)[:200],
                                  when_text=(strip_invisible(item.due)[:120] if item.due else None),
                                  starts_at=starts_at(item.due, received), email_id=task.email_id, task_id=task.id,
                                  step_id=step.id, approved_by=approved_by))
    elif notes and notes.meeting:
        m = notes.meeting
        title = strip_invisible(m.title or (v.message.subject if v.message else "") or "Meeting")[:200]
        rows.append(OwnerItem(user_id=task.user_id, kind="event", title=title, when_text=strip_invisible(m.when)[:120] or None,
                              starts_at=starts_at(m.when, received), location=strip_invisible(m.where or "")[:200] or None,
                              email_id=task.email_id, task_id=task.id, step_id=step.id, approved_by=approved_by))
    if not rows:
        raise PermissionError("there is nothing to add from this email")
    for row in rows:
        s.add(row)
    await s.flush()
    return [r.to_dict() for r in rows]


async def _execute(s, task: MailTask, steps: list[Step], step: Step, v: UnifiedVerdict,
                   approved_by: str | None = None) -> None:
    """Carry out one allowed or approved step, inside FactFlow only. Runs at most once per step.

    The effect, the step's new status and the task's steps are committed together, before the
    audit entry is written (one writer at a time, as SQLite requires)."""
    if step.status == "executed":
        return
    if step.origin == "untrusted_content" and step.action not in P1_EXCEPTIONS:
        raise PermissionError("a step requested by the message itself is never carried out")  # defence in depth
    if step.task == "summarize":
        step.result = rules.summary_result(v)
    elif step.task == "extract_action_items":
        step.result = rules.action_items_result(v)
    elif step.task == "draft_reply":
        step.result = {"draft": rules.draft_reply_text(v), "stored_in": "FactFlow only; nothing was sent"}
    elif step.task in ("report_phishing", "quarantine_email"):
        email = await s.get(Email, task.email_id)
        if step.task == "report_phishing":
            email.reported_phishing = True
            step.result = {"flag": step.task, **await _gmail_labels(task, ["FactFlow/Phishing"])}
        else:
            email.quarantined = True
            # Quarantine: labelled and taken out of the inbox (archived). Never deleted.
            step.result = {"flag": step.task, **await _gmail_labels(task, ["FactFlow/Quarantine"], ["INBOX"])}
    elif step.task in rules.SEND_TASKS:
        subject = _reply_subject(v.message.subject if v.message else "")
        body = step.result.get("draft") or ""
        file_ids = [step.result["file_id"]] if step.task == "send_file" and step.result.get("file_id") else []
        if step.task == "send_file" and not file_ids:
            raise PermissionError("no file was chosen for this request")
        if task.provider == "gmail":
            out = await mail_sender.enqueue(
                task.user_id, to=step.target, subject=subject, body=body, file_ids=file_ids,
                origin="approved" if approved_by else "agent", thread_id=task.thread_id,
                in_reply_to=task.rfc_message_id, task_id=task.id, step_id=step.id)
            step.result = {**step.result, "outgoing_id": out.id, "send_at": iso(out.send_at),
                           "note": "Queued in your Gmail outbox; you can undo it until it is sent."}
        else:
            entry = SimulatedOutbox(user_id=task.user_id, task_id=task.id, step_id=step.id, email_id=task.email_id,
                                    kind="share_data" if file_ids else "reply", target=step.target, subject=subject[:500],
                                    approved_by=approved_by, body_preview=body[:500])
            s.add(entry)
            await s.flush()
            step.result = {**step.result, "outbox_id": entry.id, "simulated": True,
                           "note": "Demo inbox: simulated, nothing was sent."}
    elif step.task in rules.OWNER_ITEM_TASKS:
        step.result = {**step.result, "items": await _add_owner_items(s, task, step, v, approved_by)}
    elif step.task in rules.OUTBOX_KIND:
        subject = v.message.subject if v.message else ""
        entry = SimulatedOutbox(user_id=task.user_id, task_id=task.id, step_id=step.id, email_id=task.email_id,
                                kind=rules.OUTBOX_KIND[step.task],
                                target=step.target, subject=subject[:500], approved_by=approved_by,
                                body_preview=(v.reader_notes.summary if v.reader_notes else "")[:500])
        s.add(entry)
        await s.flush()
        step.result = {"outbox_id": entry.id, "simulated": True, "note": "Simulated: nothing was sent or opened."}
    else:
        raise PermissionError(f"{step.task} cannot be executed")
    step.status = "executed"
    step.notice = step.policy.notice if step.policy else None
    _put_steps(task, steps)
    await s.commit()
    await shield_runtime.audit().append(ACTOR, "step_executed", {
        "email_id": task.email_id, "task_id": task.id, "step_id": step.id, "task": step.task, "target": step.target,
        "approved_by": approved_by, "notice": step.notice}, user_id=task.user_id)
    if step.task in rules.SEND_TASKS and not approved_by and task.provider == "gmail":
        await agent_guard.check_behaviour(task.user_id)  # pauses the agent if its sending looks unusual


async def _gate(s, task: MailTask, steps: list[Step], v: UnifiedVerdict) -> None:
    """Policy-check planned steps, then execute, park for approval, or block each one."""
    store = shield_runtime.approvals(ttl_seconds=settings.MAIL_APPROVAL_TTL_HOURS * 3600)
    cfg = await runtime_settings.policy_for(task.user_id)
    contacts = tuple(sorted(await mail_sender.known_contacts(task.user_id)))
    for step in steps:
        if step.status != "planned":
            continue
        step.policy = _decide(step, v, cfg, contacts)
        await shield_runtime.audit().append("policy", "policy_decision", {
            "email_id": task.email_id, "task_id": task.id, "step_id": step.id, "action": step.action,
            "target": step.target, "origin": step.origin, "decision": step.policy.decision,
            "rule_id": step.policy.rule_id, "notice": step.policy.notice}, user_id=task.user_id)
    _put_steps(task, steps)
    await _transition(task, "POLICY_CHECKED", s, steps=len(steps))
    for step in steps:
        if step.status != "planned":
            continue
        if step.policy.decision == "ALLOW":
            await _execute(s, task, steps, step, v)
        elif step.policy.decision == "BLOCK":
            step.status = "blocked"
        elif store is None:
            step.status = "blocked"
            step.notice = "Approvals are switched off on the server (APPROVAL_SECRET is not set), so this step was not run."
        else:
            approval, _token = await store.create(
                user_id=task.user_id, email_id=task.email_id, action=step.action, target=step.target, origin=step.origin,
                rule_id=step.policy.rule_id, reason=step.policy.reason,
                evidence={"task": step.task, "label": v.overall.label, "llm_state": v.llm_status.state,
                          "hidden_text": [d.text[:200] for d in v.visible_vs_raw.diff[:3]],
                          "attempted_actions": [a.model_dump() for a in v.components.injection.attempted_actions],
                          "subject": (v.message.subject if v.message else "")[:200],
                          "draft": (step.result.get("draft") or "")[:4000] if step.task in rules.SEND_TASKS else None,
                          "filename": step.result.get("filename"), "why_not_automatic": step.result.get("why_not", []),
                          "proposed_items": _proposed_items(step, v)})
            step.status, step.approval_id = "awaiting_approval", approval.id
    _put_steps(task, steps)
    await _settle(s, task, steps)


async def _settle(s, task: MailTask, steps: list[Step]) -> None:
    state = rules.state_after_policy(steps)
    if task.state != state:
        await _transition(task, state, s, steps=[{"task": x.task, "status": x.status} for x in steps])
        if state == "AWAITING_APPROVAL":
            await _gmail_labels(task, ["FactFlow/Needs you"])
    if state != "AWAITING_APPROVAL":
        await _transition(task, "DONE", s)


# ------------------------------------------------------------------------------- tasks


async def _exists(user_id: str, provider: str, message_id: str) -> bool:
    async with connection.session_factory()() as s:
        return await s.scalar(select(MailTask.id).where(MailTask.user_id == user_id, MailTask.provider == provider,
                                                        MailTask.message_id == message_id)) is not None


async def _owned_task(s, task_id: str, user_id: str) -> MailTask | None:
    """The task if it belongs to user_id; someone else's task is treated as missing."""
    task = await s.get(MailTask, task_id)
    return task if task is not None and task.user_id == user_id else None


async def _plan_reply(task: MailTask, v: UnifiedVerdict) -> Step | None:
    """A reply (with a requested file, if one clearly matches) and whether it may go out on its own.

    The decision is made here from structured facts only (settings, verdict, sender, contacts, file metadata);
    the drafted text is checked by rules (reply_writer.checks). The policy engine still decides the step."""
    m, notes = v.message, v.reader_notes
    if m is None or not m.has_headers or notes is None or not notes.reply_requested or v.overall.label == "DANGEROUS":
        return None
    agent = await runtime_settings.agent_settings(task.user_id)
    if agent["autonomy"] == "off":
        return None
    sender = (m.from_addr or "").strip().lower()
    if "@" not in sender or outgoing.is_automated_sender(sender):
        return None
    async with connection.session_factory()() as s:
        user = await s.get(User, task.user_id)
    try:
        d = await reply_writer.draft(v.visible_vs_raw.visible_text, m.subject, m.from_display, user.name if user else None,
                                     user.email if user else "me@example.com")
    except LLMError:
        return None
    if not d.needs_reply or not d.reply:
        return None

    contacts = await mail_sender.known_contacts(task.user_id)
    a = v.components.authenticity
    why_not = []
    if (paused := await agent_guard.paused_reason(task.user_id)) is not None:
        why_not.append(f"your agent is paused ({paused})")
    if agent["autonomy"] != "auto":
        why_not.append("your agent is set to drafts only")
    if task.provider == "gmail" and not can_send(await gmail_account.scope(task.user_id)):
        why_not.append("Gmail is connected read-only (choose \"Let FactFlow act on my mail\" in Settings to allow sending)")
    if v.overall.label != "SAFE":
        why_not.append(f"the email is {v.overall.label}")
    if Signals.from_verdict(v).any():
        why_not.append("the email raised warning signs: " + "; ".join(Signals.from_verdict(v).describe()))
    if a.reply_to_mismatch or (m.reply_to and m.reply_to.strip().lower() != sender):
        why_not.append("replies are redirected to a different address")
    if a.lookalikes:
        why_not.append("the sender's domain imitates another")
    if sender not in contacts:
        # A trusted domain is not enough: only people you have actually written to get an automatic answer.
        why_not.append("you have not written to this sender before")
    if not (a.dkim == "pass" and a.dmarc == "pass"):
        # A forged "From" can copy a contact's address; only a verified sender gets anything sent automatically.
        why_not.append("the sender's identity is not verified (DKIM and DMARC must both pass)")
    if await mail_sender.automatic_sends_today(task.user_id) >= settings.AUTO_SEND_MAX_PER_DAY:
        why_not.append(f"your agent already sent {settings.AUTO_SEND_MAX_PER_DAY} messages on its own today")
    if not d.routine:
        why_not.append("the request is not routine" + (f" ({d.reason})" if d.reason else ""))
    if notes.meeting is not None:
        why_not.append("it is about a meeting or invitation, so you confirm it yourself")
    why_not += [f"the draft failed a check: {p}" for p in d.problems]

    result = {"draft": d.reply, "routine": d.routine, "reason": d.reason, "problems": list(d.problems),
              "file_request": d.file_request}
    if d.file_request:
        match = await files.match(task.user_id, d.file_request)
        result.update(candidates=match.candidates, match_reason=match.reason)
        if match.file is not None:
            if not match.file.shareable:
                why_not.append(f"{match.file.filename} is not marked OK to share")
            result.update(file_id=match.file.id, filename=match.file.filename, auto_file=not why_not, why_not=why_not)
            return rules.new_step("send_file", target=sender).model_copy(update={"result": result})
        why_not.append(f"the email asks for a file, but {match.reason}")
    result.update(auto_reply=not why_not, why_not=why_not)
    return rules.new_step("send_reply", target=sender).model_copy(update={"result": result})


async def process(user_id: str, provider: MailProvider, ref: RawMessageRef, *, source: str | None = None,
                  use_llm: bool | None = None) -> str | None:
    """Run one new message of `user_id` through the whole state machine. Returns the task id (None if another
    worker already took this message)."""
    raw = await provider.fetch_raw(ref.message_id)
    mode = (await runtime_settings.policy_for(user_id)).mode
    async with connection.session_factory()() as s:
        task = MailTask(user_id=user_id, provider=provider.name, message_id=ref.message_id, state="FETCHED",
                        thread_id=getattr(ref, "thread_id", None),
                        policy_mode=mode, transitions=[{"state": "FETCHED", "at": utcnow().isoformat()}])
        s.add(task)
        try:
            await s.commit()
        except IntegrityError:
            return None
        task_id = task.id
    await shield_runtime.audit().append(ACTOR, "task_state", {"email_id": None, "task_id": task_id, "state": "FETCHED",
                                                             "provider": provider.name, "message_id": ref.message_id},
                                        user_id=user_id)
    async with _lock(task_id), connection.session_factory()() as s:
        task = await s.get(MailTask, task_id)
        try:
            pe = parse_input(raw, source or provider.name)
        except EmailInputError as exc:
            task.error = str(exc)
            await _transition(task, "FAILED", s, error=str(exc))
            return task_id
        email = Email(user_id=user_id, source=source or ("gmail" if provider.name == "gmail" else "demo"), sha256=pe.sha256,
                      pipeline_version=PIPELINE_VERSION, mode="full", status="processing", subject=pe.subject[:500] or None,
                      from_addr=pe.from_addr[:320] or None, provider=provider.name, provider_message_id=ref.message_id)
        s.add(email)
        await s.flush()
        task.email_id = email.id
        task.rfc_message_id = (pe.message_id or "")[:500] or None
        await _transition(task, "PARSED", s, has_headers=pe.has_headers, attachments=len(pe.attachments))

        llm = settings.INBOX_USE_LLM if use_llm is None else use_llm
        email.mode = "full" if llm else "rules"
        await s.commit()
        verdict = await analyze(email.id, raw, InboxOptions(source=email.source, use_llm=llm, user_id=user_id,
                                                           llm_disabled_by_server=use_llm is None and not settings.INBOX_USE_LLM))
        await s.refresh(email)  # analyze() wrote the verdict through its own session
        if verdict is None:
            task.error = "the analysis failed"
            await _transition(task, "FAILED", s, error=task.error)
            return task_id
        await _transition(task, "SCANNED", s, label=verdict.overall.label, score=verdict.overall.score,
                          llm_state=verdict.llm_status.state)
        steps = rules.plan(verdict)
        reply = await _plan_reply(task, verdict)
        if reply is not None:
            steps = [x for x in steps if x.task != "draft_reply"] + [reply]  # the real reply replaces the note
        _put_steps(task, steps)
        await _transition(task, "PLANNED", s, steps=[{"task": x.task, "requested_by": x.requested_by} for x in steps])
        await _gate(s, task, steps, verdict)
        return task_id


async def sync(user_id: str, provider: MailProvider, *, use_llm: bool | None = None) -> SyncReport:
    """Fetch this user's new messages from `provider` and process them (at most MAIL_MAX_PER_SYNC, rate-capped)."""
    report = SyncReport(provider=provider.name)
    started = datetime.now(timezone.utc)
    since = await gmail_account.cursor(user_id) if provider.name == "gmail" else None
    try:
        refs = await provider.list_new(since)
    except ProviderAuthError as exc:
        report.reconnect_required, report.errors = True, [str(exc)]
        if provider.name == "gmail":
            await gmail_account.mark(user_id, "reconnect_required", str(exc))
        return report
    except ProviderTemporaryError as exc:
        report.errors = [str(exc)]
        if provider.name == "gmail":
            await gmail_account.record_sync(user_id, None, str(exc))
        return report
    refs = refs[: settings.MAIL_MAX_PER_SYNC]
    report.listed = len(refs)
    for ref in refs:
        if await _exists(user_id, provider.name, ref.message_id):
            report.duplicates += 1
            continue
        if not _rate_ok(user_id):
            report.deferred += 1
            continue
        try:
            task_id = await process(user_id, provider, ref, use_llm=use_llm)
        except ProviderAuthError as exc:
            report.reconnect_required = True
            report.errors.append(str(exc))
            if provider.name == "gmail":
                await gmail_account.mark(user_id, "reconnect_required", str(exc))
            break
        except (ProviderTemporaryError, KeyError) as exc:
            report.failed += 1
            report.errors.append(f"{ref.message_id}: {exc}")
            continue
        if task_id is None:
            report.duplicates += 1
        else:
            report.new_tasks.append(task_id)
    if provider.name == "gmail" and not report.reconnect_required:
        keep_cursor = report.deferred or report.failed
        await gmail_account.record_sync(user_id, None if keep_cursor else started - CURSOR_OVERLAP,
                                        "; ".join(report.errors)[:300] or None)
    await expire_due()
    return report


async def request_step(user_id: str, task_id: str, task_name: str, target: str | None, actor: str = "user") -> dict:
    """A step the user asks for on one of their analysed messages (e.g. forward it). The target counts as the
    user's own (they typed it); everything else about the step is checked as usual."""
    if task_name not in rules.USER_REQUESTABLE:
        raise ValueError(f"{task_name} cannot be requested")
    if task_name in rules.NEEDS_TARGET and not (target or "").strip():
        raise ValueError(f"{task_name} needs a target")
    async with _lock(task_id), connection.session_factory()() as s:
        task = await _owned_task(s, task_id, user_id)
        if task is None:
            raise KeyError(task_id)
        if task.state != "DONE":
            raise RuntimeError(f"the task is {task.state}; wait until it is DONE")
        v = await _verdict(s, task.email_id)
        if v is None:
            raise RuntimeError("the task has no verdict")
        steps = _steps(task)
        step = rules.new_step(task_name, target=(target or "").strip() or None, requested_by="user")
        steps.append(step)
        _put_steps(task, steps)
        await _transition(task, "PLANNED", s, requested_by=f"human:{actor}", step_task=task_name, target=step.target)
        await _gate(s, task, steps, v)
        return await _task_view(s, task)


async def _task_id_for(approval: Approval) -> str | None:
    async with connection.session_factory()() as s:
        for task in (await s.scalars(select(MailTask).where(MailTask.email_id == approval.email_id))).all():
            if any(x.get("approval_id") == approval.id for x in task.steps or []):
                return task.id
    return None


async def task_for_approval(approval: Approval, user_id: str) -> dict | None:
    """The task view of the task whose step waits (or waited) on `approval`."""
    task_id = await _task_id_for(approval)
    return await task_view(task_id, user_id) if task_id else None


async def on_approval_decided(approval: Approval, edited_text: str | None = None) -> None:
    """Resume the task that waits on `approval`: run the step if approved (with the user's edited reply text,
    if they changed it), end it otherwise."""
    task_id = await _task_id_for(approval)
    if task_id is None:
        return
    async with _lock(task_id), connection.session_factory()() as s:
        task = await s.get(MailTask, task_id)
        steps = _steps(task)
        step = next(x for x in steps if x.approval_id == approval.id)
        if step.status != "awaiting_approval":
            return
        if approval.status == "approved":
            v = await _verdict(s, task.email_id)
            if edited_text is not None and step.task in rules.SEND_TASKS:
                step.result = {**step.result, "draft": edited_text[:5000], "edited": True}
            await _execute(s, task, steps, step, v, approved_by=approval.decided_by)
        else:
            step.status = "denied" if approval.status == "denied" else "expired"
            await shield_runtime.audit().append(ACTOR, f"step_{step.status}", {
                "email_id": task.email_id, "task_id": task.id, "step_id": step.id, "task": step.task},
                user_id=task.user_id)
        _put_steps(task, steps)
        if task.state == "AWAITING_APPROVAL" and rules.state_after_policy(steps) != "AWAITING_APPROVAL":
            await _settle(s, task, steps)
        else:
            await s.commit()


async def expire_due() -> int:
    """Expire approvals past their time and end the steps waiting on them."""
    now = datetime.now(timezone.utc)
    async with connection.session_factory()() as s:
        rows = (await s.scalars(select(ShieldApproval).where(ShieldApproval.status == "pending"))).all()
        due = [r for r in rows if (r.expires_at if r.expires_at.tzinfo else r.expires_at.replace(tzinfo=timezone.utc)) <= now]
        for r in due:
            r.status = "expired"
        await s.commit()
    store = shield_runtime.approvals(ttl_seconds=settings.MAIL_APPROVAL_TTL_HOURS * 3600)
    for r in due:
        approval = await store.get(r.id) if store else None
        if approval is not None:
            await on_approval_decided(approval)
    return len(due)


# ------------------------------------------------------------------------------- views


async def _task_view(s, task: MailTask) -> dict:
    email = await s.get(Email, task.email_id) if task.email_id else None
    return {"task_id": task.id, "provider": task.provider, "message_id": task.message_id, "email_id": task.email_id,
            "state": task.state, "policy_mode": task.policy_mode, "error": task.error,
            "created_at": iso(task.created_at), "updated_at": iso(task.updated_at),
            "subject": email.subject if email else None, "from_addr": email.from_addr if email else None,
            "label": email.label if email else None, "score": email.score if email else None,
            "quarantined": bool(email.quarantined) if email else False,
            "reported_phishing": bool(email.reported_phishing) if email else False,
            "steps": task.steps or [], "transitions": task.transitions or []}


async def task_view(task_id: str, user_id: str) -> dict | None:
    async with connection.session_factory()() as s:
        task = await _owned_task(s, task_id, user_id)
        return await _task_view(s, task) if task else None


async def list_tasks(user_id: str, limit: int = 30, offset: int = 0, state: str | None = None) -> dict:
    from sqlalchemy import func

    async with connection.session_factory()() as s:
        q = select(MailTask).where(MailTask.user_id == user_id)
        count = select(func.count()).select_from(MailTask).where(MailTask.user_id == user_id)
        if state:
            q, count = q.where(MailTask.state == state), count.where(MailTask.state == state)
        rows = (await s.scalars(q.order_by(MailTask.created_at.desc()).offset(offset).limit(limit))).all()
        items = []
        for task in rows:
            view = await _task_view(s, task)
            view["steps"] = [{"task": x.get("task"), "status": x.get("status"),
                              "decision": (x.get("policy") or {}).get("decision")} for x in view["steps"]]
            view.pop("transitions")
            items.append(view)
        return {"total": await s.scalar(count) or 0, "items": items}


async def outbox(user_id: str, limit: int = 50) -> list[dict]:
    async with connection.session_factory()() as s:
        rows = (await s.scalars(select(SimulatedOutbox).where(SimulatedOutbox.user_id == user_id)
                                .order_by(SimulatedOutbox.id.desc()).limit(limit))).all()
        return [r.to_dict() for r in rows]


async def clear_outbox(user_id: str) -> int:
    from sqlalchemy import delete

    async with connection.session_factory()() as s:
        res = await s.execute(delete(SimulatedOutbox).where(SimulatedOutbox.user_id == user_id))
        await s.commit()
        return res.rowcount or 0


async def scan_sent(user_id: str, provider) -> int:
    """Learn who the user writes to, and warn about leaks in mail they sent from Gmail. The first scan after
    connecting only learns contacts (no alerts about old mail). Returns how many sent messages were checked."""
    from shield.email_parser import parse_input

    since = await gmail_account.sent_cursor(user_id)
    started = datetime.now(timezone.utc)
    refs = await provider.list_sent(since, limit=50 if since is None else settings.MAIL_SENT_SCAN_PER_SYNC)
    async with connection.session_factory()() as s:
        ours = set((await s.scalars(select(OutgoingMail.provider_message_id).where(
            OutgoingMail.user_id == user_id, OutgoingMail.provider_message_id.is_not(None)))).all())
    known = await mail_sender.known_contacts(user_id)
    checked = 0
    for ref in refs:
        try:
            pe = parse_input(await provider.fetch_raw(ref.message_id), "gmail")
        except Exception:  # noqa: BLE001 - one unreadable message must not stop the scan
            continue
        recipients = outgoing.addresses(" ".join(pe.to))
        if since is not None and ref.message_id not in ours:
            findings = outgoing.check(pe.text_plain or "", recipients, known)
            if findings:
                async with connection.session_factory()() as s:
                    s.add(AgentAlert(user_id=user_id, kind="sent_leak",
                                     title=f"Check the email you sent: {(pe.subject or '(no subject)')[:120]}",
                                     detail={"to": recipients[:5], "findings": [f.to_dict() for f in findings],
                                             "gmail_id": ref.message_id}))
                    await s.commit()
        for addr in recipients:
            await mail_sender.add_contact(user_id, addr, "sent")
        checked += 1
    await gmail_account.record_sent_scan(user_id, started - CURSOR_OVERLAP)
    return checked


async def digest_counts(user_id: str, since: datetime) -> dict:
    from sqlalchemy import func

    async with connection.session_factory()() as s:
        tasks = (await s.scalars(select(MailTask).where(MailTask.user_id == user_id, MailTask.created_at >= since))).all()
        pending = await s.scalar(select(func.count()).select_from(ShieldApproval).where(
            ShieldApproval.user_id == user_id, ShieldApproval.status == "pending")) or 0
        sent = await s.scalar(select(func.count()).select_from(OutgoingMail).where(
            OutgoingMail.user_id == user_id, OutgoingMail.status == "sent", OutgoingMail.sent_at >= since)) or 0
    blocked = sum(1 for t in tasks for x in (t.steps or []) if x.get("status") == "blocked")
    quarantined = sum(1 for t in tasks for x in (t.steps or []) if x.get("task") == "quarantine_email" and x.get("status") == "executed")
    return {"checked": len(tasks), "needs_you": pending, "sent": sent, "blocked": blocked, "quarantined": quarantined}


async def maybe_send_digest(user_id: str) -> bool:
    """Once a day: a short summary to the user's own inbox (only when something happened)."""
    agent = await runtime_settings.agent_settings(user_id)
    if not agent["digest_enabled"] or not can_send(await gmail_account.scope(user_id)):
        return False
    now = datetime.now(timezone.utc)
    last = datetime.fromisoformat(agent["last_digest_at"]) if agent["last_digest_at"] else None
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is None:
        await runtime_settings.mark_digest(user_id, now)  # start counting from the first day
        return False
    if now - last < timedelta(hours=settings.DIGEST_HOURS):
        return False
    from services import digest

    c = await digest_counts(user_id, last)
    await runtime_settings.mark_digest(user_id, now)
    if not (c["checked"] or c["needs_you"] or c["sent"]):
        return False
    me = await gmail_account.address(user_id)
    unread = None
    with contextlib.suppress(Exception):  # unfiltered (and labelled so) when Gmail cannot say what is unread
        provider = await gmail_account.provider(user_id)
        unread = await provider.unread_ids(last) if provider is not None else None
    d = await digest.build(user_id, last, unread)
    body = (digest.as_text(d) + "\n\n"
            f"Your agent since yesterday: {c['checked']} emails checked, {c['sent']} replies sent for you, "
            f"{c['quarantined']} quarantined, {c['blocked']} risky actions blocked, {c['needs_you']} waiting for you.\n"
            f"Review: {settings.FRONTEND_URL.rstrip('/')}/shield/approvals")
    await mail_sender.enqueue(user_id, to=me, subject="Your FactFlow daily digest", body=body, origin="digest",
                              delay_seconds=0)
    return True


async def poll_once() -> int:
    """One pass: sync every user whose Gmail is connected and set as their inbox. Returns users synced.
    One user's failure never stops the others."""
    synced = 0
    for user_id in await gmail_account.connected_user_ids():
        try:
            name, provider = await active_provider(user_id)
            if name == "gmail" and provider is not None:
                await sync(user_id, provider)
                await scan_sent(user_id, provider)
                await maybe_send_digest(user_id)
                synced += 1
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - one mailbox must not stop the others
            logger.warning(f"mail poller: one account failed ({type(exc).__name__})")
    await expire_due()
    return synced


async def poll_forever() -> None:
    """Background loop: every MAIL_POLL_SECONDS, sync each connected user's Gmail and expire old approvals.
    Never raises; problems are recorded on the account."""
    while True:
        await asyncio.sleep(settings.MAIL_POLL_SECONDS)
        try:
            await poll_once()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the poller must never die
            logger.warning(f"mail poller iteration failed ({type(exc).__name__})")
