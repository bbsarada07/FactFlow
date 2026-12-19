"""Sign in with a one-time code sent by email.

A code is 6 random digits, valid for CODE_TTL, usable once, and dead after MAX_ATTEMPTS wrong guesses. Only an HMAC of
it is stored (keyed with SECRET_KEY), so a database leak shows no usable codes. Asking again replaces the old code.
Mail goes out over SMTP with TLS (SMTP_* settings); without them this way of signing in is switched off.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from loguru import logger
from sqlalchemy import delete, update

from config import settings
from database import connection
from database.models import LoginCode, utcnow
from services.auth import EMAIL_SUB, _aware
from services.google_login import GoogleIdentity, LoginError

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5
_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")


def configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD
                and len(settings.SECRET_KEY or "") >= 32)


def clean_email(raw: str) -> str:
    email = (raw or "").strip().lower()
    if len(email) > 320 or not _EMAIL.fullmatch(email):
        raise LoginError("bad_email", "Enter a valid email address.")
    return email


def _hash(email: str, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"login-code:{email}:{code}".encode(), hashlib.sha256).hexdigest()


def _message(email: str, code: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"{code} is your FactFlow sign-in code"
    msg["From"] = settings.SMTP_FROM or f"FactFlow <{settings.SMTP_USER}>"
    msg["To"] = email
    msg.set_content(
        f"Your FactFlow sign-in code is {code}\n\nIt works once, for the next 10 minutes. "
        "Never share it: FactFlow will not ask you for it by phone or message.\n\n"
        "If you did not ask for this code, ignore this email.\n")
    return msg


def _send(msg: EmailMessage) -> None:
    """Blocking SMTP over TLS. Tests replace this."""
    tls = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20, context=tls)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20)
    with server:
        if settings.SMTP_PORT != 465:
            server.starttls(context=tls)
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def send_code(raw_email: str) -> None:
    """Make a new code for this address and email it. Raises LoginError."""
    if not configured():
        raise LoginError("not_configured", "Email codes are not set up on this server yet.")
    email = clean_email(raw_email)
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = utcnow()
    async with connection.session_factory()() as s:
        row = await s.get(LoginCode, email)
        if row is not None and now - _aware(row.sent_at) < RESEND_AFTER:
            raise LoginError("too_soon", "A code was just sent. Wait a minute before asking for another.")
        if row is None:
            row = LoginCode(email=email)
            s.add(row)
        row.code_hash, row.sent_at, row.expires_at, row.attempts = _hash(email, code), now, now + CODE_TTL, 0
        await s.execute(delete(LoginCode).where(LoginCode.expires_at < now - timedelta(days=1)))
        await s.commit()
    try:
        await asyncio.to_thread(_send, _message(email, code))
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning(f"sign-in code not sent ({type(exc).__name__})")
        async with connection.session_factory()() as s:  # let the person try again at once
            await s.execute(delete(LoginCode).where(LoginCode.email == email))
            await s.commit()
        raise LoginError("mail_failed", "The code could not be sent. Check the address and try again.") from None


async def check_code(raw_email: str, code: str) -> GoogleIdentity:
    """The identity for a correct code. Every guess is counted before it is compared. Raises LoginError."""
    email = clean_email(raw_email)
    wrong = LoginError("bad_code", "That code is wrong or has expired. Check it, or ask for a new one.")
    code_hash = _hash(email, (code or "").strip())
    async with connection.session_factory()() as s:
        counted = await s.execute(update(LoginCode).where(
            LoginCode.email == email, LoginCode.attempts < MAX_ATTEMPTS, LoginCode.expires_at > utcnow(),
        ).values(attempts=LoginCode.attempts + 1))
        await s.commit()
        if counted.rowcount != 1:
            raise wrong
        # Deleting the matching row is the check, so two requests can never both use one code.
        used = await s.execute(delete(LoginCode).where(LoginCode.email == email, LoginCode.code_hash == code_hash))
        await s.commit()
        if used.rowcount != 1:
            raise wrong
    return GoogleIdentity(f"{EMAIL_SUB}{hashlib.sha256(email.encode()).hexdigest()[:40]}", email, None, None)
