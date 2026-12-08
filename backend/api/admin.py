"""/api/admin: the global kill switch for every user's agent (admins only, ADMIN_EMAILS)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from services import agent_guard, auth
from services.auth import CurrentUser

router = APIRouter(prefix="/api/admin", tags=["admin"])


class PauseRequest(BaseModel):
    paused: bool
    reason: str = Field("", max_length=200)


@router.get("/agents")
async def agents_state(_admin: CurrentUser = Depends(auth.require_admin)):
    """Whether every agent is paused right now, and why."""
    pause = await agent_guard.global_pause()
    return {"paused": pause is not None, **(pause or {"reason": None, "by": None, "at": None})}


@router.put("/agents")
async def set_agents_state(body: PauseRequest, admin: CurrentUser = Depends(auth.require_admin)):
    """Pause (or resume) every user's agent at once. While paused, agents still check and quarantine mail but send
    nothing on their own, and automatic messages already queued are held."""
    pause = await agent_guard.set_global_pause(body.paused, admin.actor, body.reason)
    return {"paused": pause is not None, **(pause or {"reason": None, "by": None, "at": None})}
