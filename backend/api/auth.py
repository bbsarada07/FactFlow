"""/api/auth: sign in (Google, Firebase, emailed code), sign out, and who is signed in."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from loguru import logger
from pydantic import BaseModel, Field

from api.verify import RateLimiter
from config import settings
from services import auth, email_code, firebase_login, google_login, shield_runtime
from services.auth import CurrentUser

router = APIRouter(prefix="/api/auth", tags=["auth"])
login_limiter = RateLimiter(30, noun="sign-in attempts")
code_limiter = RateLimiter(5, noun="sign-in codes", window=3600)  # emails to one address
code_total_limiter = RateLimiter(100, noun="sign-in codes", window=3600)  # all addresses: protects the mailbox


def _to_login(error: str) -> RedirectResponse:
    resp = RedirectResponse(f"/login?error={error}", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(google_login.STATE_COOKIE, path="/api/auth")
    return resp


@router.get("/google/login")
async def google_start(request: Request, next: str = Query("/", max_length=500)):  # noqa: A002 - query name
    """Send the browser to Google's account chooser."""
    login_limiter.check(request.client.host if request.client else "unknown")
    try:
        url, cookie = google_login.start(next)
    except google_login.LoginError as exc:
        return _to_login(exc.code)
    resp = RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)
    resp.set_cookie(google_login.STATE_COOKIE, cookie, max_age=google_login.STATE_TTL_SECONDS, httponly=True,
                    secure=auth.cookie_secure(), samesite="lax", path="/api/auth")
    return resp


@router.get("/google/callback")
async def google_callback(request: Request, code: str | None = Query(None, max_length=2048),
                          state: str | None = Query(None, max_length=256), error: str | None = Query(None, max_length=100)):
    """Google redirects here. On success: a new session and a redirect to where the user was going."""
    login_limiter.check(request.client.host if request.client else "unknown")
    if error or not code or not state:
        return _to_login("cancelled" if error else "missing_code")
    try:
        identity, next_path = await google_login.finish(code, state, request.cookies.get(google_login.STATE_COOKIE))
    except google_login.LoginError as exc:
        logger.info(f"sign-in refused: {exc.code}")
        return _to_login(exc.code)
    allowed = auth.email_list(settings.ALLOWED_EMAILS)
    if allowed and identity.email not in allowed:
        return _to_login("not_allowed")
    try:
        user = await auth.upsert_user(identity.sub, identity.email, identity.name, identity.picture)
    except PermissionError:
        return _to_login("account_conflict")
    token, csrf = await auth.create_session(user.id, request.headers.get("user-agent"))
    await shield_runtime.audit().append(f"user:{user.email}", "signed_in", {"via": "google"}, user_id=user.id)
    resp = RedirectResponse(next_path, status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(google_login.STATE_COOKIE, path="/api/auth")
    auth.set_session_cookies(resp, token, csrf)
    return resp


class FirebaseSignIn(BaseModel):
    id_token: str = Field(min_length=20, max_length=8192)


class CodeRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class CodeCheck(CodeRequest):
    code: str = Field(min_length=6, max_length=12)


_STATUS = {"not_configured": 503, "google_unreachable": 503, "mail_failed": 502, "too_soon": 429, "bad_email": 422,
           "email_not_verified": 403, "not_allowed": 403, "account_conflict": 409}


def _refused(code: str, message: str) -> HTTPException:
    return HTTPException(_STATUS.get(code, 401), {"code": code, "message": message})


async def _start_session(request: Request, identity: google_login.GoogleIdentity, via: str) -> JSONResponse:
    """The same invite list, account and session as Google sign-in, answered as JSON."""
    allowed = auth.email_list(settings.ALLOWED_EMAILS)
    if allowed and identity.email not in allowed:
        raise _refused("not_allowed", "FactFlow is in private testing and this email is not on the invite list yet.")
    try:
        user = await auth.upsert_user(identity.sub, identity.email, identity.name, identity.picture)
    except PermissionError as exc:
        raise _refused("account_conflict", str(exc)) from None
    token, csrf = await auth.create_session(user.id, request.headers.get("user-agent"))
    await shield_runtime.audit().append(f"user:{user.email}", "signed_in", {"via": via}, user_id=user.id)
    resp = JSONResponse({"user": user.to_dict(), "csrf_token": csrf})
    auth.set_session_cookies(resp, token, csrf)
    return resp


@router.post("/firebase")
async def firebase_sign_in(body: FirebaseSignIn, request: Request):
    """Exchange a Firebase ID token (Google, or email and password) for a FactFlow session."""
    login_limiter.check(request.client.host if request.client else "unknown")
    try:
        identity, provider = await firebase_login.verify(body.id_token)
    except google_login.LoginError as exc:
        logger.info(f"sign-in refused: {exc.code}")
        raise _refused(exc.code, str(exc)) from None
    return await _start_session(request, identity, f"firebase:{provider}")


@router.post("/email-code", status_code=status.HTTP_202_ACCEPTED)
async def send_email_code(body: CodeRequest, request: Request):
    """Email a 6-digit sign-in code. The answer is the same whether or not the address has an account."""
    login_limiter.check(request.client.host if request.client else "unknown")
    try:
        if not email_code.configured():
            raise google_login.LoginError("not_configured", "Email codes are not set up on this server yet.")
        email = email_code.clean_email(body.email)
        code_limiter.check(email)
        code_total_limiter.check("all")
        await email_code.send_code(email)
    except google_login.LoginError as exc:
        raise _refused(exc.code, str(exc)) from None
    return {"sent": True, "expires_in": int(email_code.CODE_TTL.total_seconds())}


@router.post("/email-code/verify")
async def verify_email_code(body: CodeCheck, request: Request):
    """Sign in with the emailed code."""
    login_limiter.check(request.client.host if request.client else "unknown")
    try:
        identity = await email_code.check_code(body.email, body.code)
    except google_login.LoginError as exc:
        raise _refused(exc.code, str(exc)) from None
    return await _start_session(request, identity, "email_code")


@router.get("/me")
async def me(request: Request):
    """The signed-in user and the CSRF token to send with changes; 401 when signed out."""
    user = await auth.optional_user(request)
    if user is None:
        return JSONResponse({"detail": "Not signed in", "google_configured": google_login.configured(),
                             "firebase": firebase_login.configured(), "email_code": email_code.configured()},
                            status_code=status.HTTP_401_UNAUTHORIZED)
    from database import connection
    from database.models import User

    async with connection.session_factory()() as s:
        row = await s.get(User, user.id)
    return {"user": row.to_dict(), "csrf_token": user.csrf_token, "via": user.via}


@router.post("/logout")
async def logout(user: CurrentUser = Depends(auth.session_user)):
    """End this browser's session."""
    await auth.end_session(user.session_id)
    await shield_runtime.audit().append(user.actor, "signed_out", {}, user_id=user.id)
    resp = JSONResponse({"signed_out": True})
    auth.clear_session_cookies(resp)
    return resp


@router.post("/logout-everywhere")
async def logout_everywhere(user: CurrentUser = Depends(auth.session_user)):
    """End every session of this user (all browsers)."""
    await auth.end_all_sessions(user.id)
    await shield_runtime.audit().append(user.actor, "signed_out_everywhere", {}, user_id=user.id)
    resp = JSONResponse({"signed_out": True})
    auth.clear_session_cookies(resp)
    return resp
