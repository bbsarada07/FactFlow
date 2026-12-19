"""Sign in with Firebase Authentication (Google or email and password).

The website signs the person in with Firebase and sends the resulting ID token here once. This module checks the
token's signature against Google's published certificates, and that it was issued for our own Firebase project,
has not expired, and carries a verified email address. The caller then starts a normal FactFlow session, so the
rest of the app does not know or care how the person signed in.

A password account whose email is not verified is refused: otherwise anyone could register somebody else's address.
"""
from __future__ import annotations

import re
import time

import httpx
from google.auth import exceptions as google_exceptions
from google.auth import jwt

from config import settings
from services.auth import FIREBASE_SUB
from services.google_login import GoogleIdentity, LoginError

CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
PROVIDERS = {"google.com", "password"}
# Tests replace this with a fake Google.
HTTP_TRANSPORT: httpx.AsyncBaseTransport | None = None
_certs: dict[str, str] = {}
_certs_until = 0.0


def configured() -> bool:
    return bool(settings.FIREBASE_PROJECT_ID)


async def _certificates(kid: str) -> dict[str, str]:
    """Google's current signing certificates, kept for as long as Google says they may be."""
    global _certs, _certs_until
    if kid in _certs and time.monotonic() < _certs_until:
        return _certs
    try:
        async with httpx.AsyncClient(transport=HTTP_TRANSPORT, timeout=15) as client:
            resp = await client.get(CERTS_URL)
            resp.raise_for_status()
            certs = resp.json()
    except (httpx.HTTPError, ValueError):
        raise LoginError("google_unreachable") from None
    m = re.search(r"max-age=(\d+)", resp.headers.get("cache-control", ""))
    _certs, _certs_until = certs, time.monotonic() + (int(m.group(1)) if m else 300)
    return certs


async def verify(id_token: str) -> tuple[GoogleIdentity, str]:
    """(identity, provider) for a valid ID token of our project. Raises LoginError."""
    if not configured():
        raise LoginError("not_configured", "Firebase sign-in is not set up on the server")
    project = settings.FIREBASE_PROJECT_ID
    try:
        header = jwt.decode_header(id_token)
        if header.get("alg") != "RS256" or not header.get("kid"):
            raise LoginError("bad_token", "Unexpected token type")
        claims = jwt.decode(id_token, certs=await _certificates(str(header["kid"])), audience=project,
                            clock_skew_in_seconds=10)
    except (ValueError, google_exceptions.GoogleAuthError):
        raise LoginError("bad_token", "The sign-in token could not be verified") from None
    uid = claims.get("sub")
    if claims.get("iss") != f"https://securetoken.google.com/{project}" or not isinstance(uid, str) or not uid:
        raise LoginError("bad_token", "The sign-in token was not issued for FactFlow")
    info = claims.get("firebase") or {}
    provider = info.get("sign_in_provider")
    if provider not in PROVIDERS:
        raise LoginError("bad_token", "This way of signing in is not enabled")
    email = str(claims.get("email") or "").strip().lower()
    if not email or claims.get("email_verified") is not True:
        raise LoginError("email_not_verified", "Verify your email address first: open the link we sent you.")
    # The Google account ID is the same one the direct Google sign-in stores, so existing accounts are found again.
    google_ids = (info.get("identities") or {}).get("google.com") or []
    sub = str(google_ids[0]) if google_ids else f"{FIREBASE_SUB}{uid}"
    return GoogleIdentity(sub, email, claims.get("name"), claims.get("picture")), provider
