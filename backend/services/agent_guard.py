"""Stop conditions and behaviour monitoring for the mail agent.

Three ways an agent stops, all enforced in code the agent's own output cannot reach:

- The global kill switch (an admin, or AGENTS_PAUSED=true on the server) pauses every user's agent at once.
- A user's own pause: "Stop everything" cancels every queued message, turns autonomy off and pauses the agent.
- The behaviour monitor pauses one user's agent by itself when its actions look unusual, even if each action was
  allowed on its own: a burst of automatic sends, several files sent in an hour, mail to many different addresses
  in an hour, or a flood of dangerous mail aimed at the account. The owner is told why and resumes it in Settings.

While paused, the agent still reads, checks and quarantines (protective steps), but sends nothing on its own, and
the dispatcher holds every automatic message already queued. Messages a person approved or wrote are not held.
Resuming gives held messages a fresh undo window. Every pause, resume and security-relevant setting change is in
the audit log and raises an alert to the account owner.
"""
from __future__ import annotations

from datetime import timedelta

from loguru import logger
from sqlalchemy import func, select, update

from config import settings
from database import connection
from database.models import AgentAlert, Email, OutgoingMail, RuntimeSetting, UserSettings, utcnow
from services import shield_runtime

GLOBAL_KEY = "agents_paused"


# ------------------------------------------------------------------------------------------- global switch


async def _get(s, key: str) -> RuntimeSetting | None:
    return await s.get(RuntimeSetting, key)


async def global_pause() -> dict | None:
    """The global pause, or None. AGENTS_PAUSED=true on the server always wins."""
    if settings.AGENTS_PAUSED:
        return {"reason": "Paused by the server operator (AGENTS_PAUSED).", "by": "server", "at": None}
    async with connection.session_factory()() as s:
        flag, why, who = await _get(s, GLOBAL_KEY), await _get(s, GLOBAL_KEY + ".reason"), await _get(s, GLOBAL_KEY + ".by")
    if flag is None or flag.value != "1":
        return None
    return {"reason": (why.value if why and why.value else "Paused by an admin."), "by": who.value if who else None,
            "at": flag.updated_at.isoformat() if flag.updated_at else None}


async def set_global_pause(paused: bool, actor: str, reason: str = "") -> dict | None:
    values = {GLOBAL_KEY: "1" if paused else None, GLOBAL_KEY + ".reason": (reason or "Paused by an admin.")[:64] if paused else None,
              GLOBAL_KEY + ".by": actor[:64] if paused else None}
    async with connection.session_factory()() as s:
        for key, value in values.items():
            row = await _get(s, key)
            if row is None:
                row = RuntimeSetting(key=key)
                s.add(row)
            row.value, row.updated_at = value, utcnow()
        await s.commit()
    await shield_runtime.audit().append(actor, "agents_paused_globally" if paused else "agents_resumed_globally",
                                        {"reason": reason[:200]})
    logger.warning(f"Global agent pause {'ON' if paused else 'OFF'} by {actor}: {reason}")
    return await global_pause()


# ---------------------------------------------------------------------------------------------- one user


async def _settings_row(s, user_id: str) -> UserSettings:
    row = await s.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(user_id=user_id)
        s.add(row)
    return row


async def user_pause(user_id: str) -> dict | None:
    async with connection.session_factory()() as s:
        row = await s.get(UserSettings, user_id)
    if row is None or row.paused_at is None:
        return None
    return {"reason": row.paused_reason or "Paused.", "by": row.paused_by, "at": row.paused_at.isoformat()}


async def pause_state(user_id: str) -> dict:
    """What the UI shows: {paused, scope: global|user|None, reason, by, at}."""
    g = await global_pause()
    if g:
        return {"paused": True, "scope": "global", **g}
    u = await user_pause(user_id)
    if u:
        return {"paused": True, "scope": "user", **u}
    return {"paused": False, "scope": None, "reason": None, "by": None, "at": None}


async def paused_reason(user_id: str) -> str | None:
    state = await pause_state(user_id)
    return state["reason"] if state["paused"] else None


async def alert(user_id: str, kind: str, title: str, detail: dict | None = None) -> None:
    async with connection.session_factory()() as s:
        s.add(AgentAlert(user_id=user_id, kind=kind, title=title[:300], detail=detail or {}))
        await s.commit()


async def pause_user(user_id: str, reason: str, actor: str, detail: dict | None = None) -> None:
    async with connection.session_factory()() as s:
        row = await _settings_row(s, user_id)
        if row.paused_at is not None:
            return  # already paused: keep the first reason
        row.paused_at, row.paused_reason, row.paused_by = utcnow(), reason[:300], actor[:32]
        await s.commit()
    await shield_runtime.audit().append(actor, "agent_paused", {"reason": reason, **(detail or {})}, user_id=user_id)
    await alert(user_id, "agent_paused", f"Your agent was paused: {reason}",
                {"reason": reason, "by": actor, **(detail or {})})


async def resume_user(user_id: str, actor: str) -> dict:
    """Lift the user's own pause (not a global one). Held automatic messages get a fresh undo window."""
    async with connection.session_factory()() as s:
        row = await s.get(UserSettings, user_id)
        if row is not None:
            row.paused_at = row.paused_reason = row.paused_by = None
        await s.execute(update(OutgoingMail).where(OutgoingMail.user_id == user_id, OutgoingMail.status == "scheduled")
                        .values(send_at=utcnow() + timedelta(seconds=settings.MAIL_SEND_DELAY_SECONDS)))
        await s.commit()
    await shield_runtime.audit().append(actor, "agent_resumed", {}, user_id=user_id)
    return await pause_state(user_id)


async def stop_everything(user_id: str, actor: str) -> dict:
    """The user's emergency stop: cancel every queued message, turn autonomy off and pause the agent."""
    async with connection.session_factory()() as s:
        result = await s.execute(update(OutgoingMail).where(OutgoingMail.user_id == user_id,
                                                            OutgoingMail.status == "scheduled")
                                 .values(status="cancelled", error="Cancelled by Stop everything"))
        cancelled = result.rowcount or 0
        row = await _settings_row(s, user_id)
        row.autonomy = "off"
        await s.commit()
    await pause_user(user_id, "you pressed Stop everything", actor, {"cancelled": cancelled})
    return {"cancelled": cancelled, **(await pause_state(user_id))}


# -------------------------------------------------------------------------------------- behaviour monitor


async def check_behaviour(user_id: str) -> str | None:
    """Pause the user's agent if its recent activity looks unusual. Returns the reason, or None when all is normal.

    Each rule looks at what the agent itself queued (origin "agent"), so a person's own sends never trip it."""
    now = utcnow()
    async with connection.session_factory()() as s:
        def agent_sends(since):
            return select(OutgoingMail).where(OutgoingMail.user_id == user_id, OutgoingMail.origin == "agent",
                                              OutgoingMail.created_at >= since)

        burst = len((await s.scalars(agent_sends(now - timedelta(minutes=10)))).all())
        hour = (await s.scalars(agent_sends(now - timedelta(hours=1)))).all()
        files = sum(1 for r in hour if r.file_ids)
        recipients = len({(r.to_addr or "").lower() for r in hour})
        dangerous = await s.scalar(select(func.count()).select_from(Email).where(
            Email.user_id == user_id, Email.label == "DANGEROUS", Email.created_at >= now - timedelta(hours=1))) or 0

    reason, detail = None, {}
    if burst > settings.MONITOR_MAX_SENDS_10MIN:
        reason, detail = f"it queued {burst} messages in 10 minutes", {"sends_10min": burst}
    elif files > settings.MONITOR_MAX_FILES_HOUR:
        reason, detail = f"it sent {files} files in an hour", {"files_hour": files}
    elif recipients > settings.MONITOR_MAX_RECIPIENTS_HOUR:
        reason, detail = f"it wrote to {recipients} different addresses in an hour", {"recipients_hour": recipients}
    elif dangerous > settings.MONITOR_MAX_DANGEROUS_HOUR:
        reason, detail = f"{dangerous} dangerous emails arrived in an hour (a possible attack)", {"dangerous_hour": dangerous}
    if reason:
        await pause_user(user_id, f"unusual activity: {reason}", "monitor", detail)
    return reason


# ------------------------------------------------------------------------------------ security changes


async def security_change(user_id: str, actor: str, what: str, detail: dict | None = None) -> None:
    """Tell the owner whenever their agent gets more power: looser safety rules, automatic sending, wider Gmail
    access, a new extension token. A change they did not make is how a hijacked account shows itself."""
    await alert(user_id, "security_change", what, {"by": actor, **(detail or {})})
