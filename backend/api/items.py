"""/api/items: the owner's tasks and calendar events created from emails (R2).

Items exist only after the owner approved the agent's proposal (steps propose_task / propose_calendar_event, policy
P8). Here the owner can list them, mark a task done or undone, delete one, and download an event as an .ics file
or open it in Google Calendar. Every route is scoped to the signed-in owner; another user's item is a 404.
"""
from datetime import timedelta, timezone
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from config import settings
from database import connection
from database.models import OwnerItem
from services import auth, shield_runtime
from services.auth import CurrentUser

router = APIRouter(prefix="/api/items", tags=["items"])
EVENT_LENGTH = timedelta(hours=1)


class ItemUpdate(BaseModel):
    status: Literal["open", "done"]


def _calendar_link(item: OwnerItem) -> str:
    params = {"action": "TEMPLATE", "text": item.title,
              "details": f"Added by FactFlow from an email.{(' When: ' + item.when_text) if item.when_text else ''}"}
    if item.starts_at:
        fmt = "%Y%m%dT%H%M%SZ"
        start = item.starts_at.astimezone(timezone.utc)
        params["dates"] = f"{start.strftime(fmt)}/{(start + EVENT_LENGTH).strftime(fmt)}"
    if item.location:
        params["location"] = item.location
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def _view(item: OwnerItem) -> dict:
    out = item.to_dict()
    out["email_link"] = f"{settings.FRONTEND_URL.rstrip('/')}/shield/report/{item.email_id}" if item.email_id else None
    if item.kind == "event":
        out["google_calendar_url"] = _calendar_link(item)
        out["ics_url"] = f"/api/items/{item.id}/ics" if item.starts_at else None
    return out


async def _own(session, item_id: str, user: CurrentUser) -> OwnerItem:
    item = await session.get(OwnerItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return item


@router.get("")
async def list_items(user: CurrentUser = Depends(auth.current_user)):
    async with connection.session_factory()() as s:
        rows = (await s.scalars(select(OwnerItem).where(OwnerItem.user_id == user.id)
                                .order_by(OwnerItem.status, OwnerItem.created_at.desc()).limit(200))).all()
        return {"items": [_view(r) for r in rows]}


@router.put("/{item_id}")
async def update_item(item_id: str, body: ItemUpdate, user: CurrentUser = Depends(auth.session_user)):
    async with connection.session_factory()() as s:
        item = await _own(s, item_id, user)
        item.status = body.status
        await s.commit()
        view = _view(item)
    await shield_runtime.audit().append(user.actor, "item_updated", {"item_id": item_id, "status": body.status},
                                        user_id=user.id)
    return view


@router.delete("/{item_id}")
async def delete_item(item_id: str, user: CurrentUser = Depends(auth.session_user)):
    async with connection.session_factory()() as s:
        item = await _own(s, item_id, user)
        await s.delete(item)
        await s.commit()
    await shield_runtime.audit().append(user.actor, "item_deleted", {"item_id": item_id}, user_id=user.id)
    return {"deleted": item_id}


def _ics_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@router.get("/{item_id}/ics")
async def item_ics(item_id: str, user: CurrentUser = Depends(auth.current_user)):
    async with connection.session_factory()() as s:
        item = await _own(s, item_id, user)
    if item.kind != "event" or item.starts_at is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This item has no date to put in a calendar")
    fmt = "%Y%m%dT%H%M%SZ"
    start = item.starts_at.astimezone(timezone.utc)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FactFlow//Owner items//EN", "BEGIN:VEVENT",
             f"UID:{item.id}@factflow", f"DTSTAMP:{item.created_at.astimezone(timezone.utc).strftime(fmt)}",
             f"DTSTART:{start.strftime(fmt)}", f"DTEND:{(start + EVENT_LENGTH).strftime(fmt)}",
             f"SUMMARY:{_ics_text(item.title)}"]
    if item.location:
        lines.append(f"LOCATION:{_ics_text(item.location)}")
    lines += ["DESCRIPTION:Added by FactFlow from an email.", "END:VEVENT", "END:VCALENDAR"]
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="factflow-{item.id[:8]}.ics"'})
