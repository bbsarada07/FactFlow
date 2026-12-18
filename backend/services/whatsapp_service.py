"""WhatsApp checks (Phase 5B/5C): one inbound message -> the inbox pipeline -> one reply to its sender.

Privacy: the sender's number exists only in memory while the reply is sent. The database and the audit
log get a salted SHA-256 of it (WHATSAPP_HASH_SALT) and the result; log lines use the 12-character hash
prefix. Message text is never stored: the analysis row keeps a verdict with the text stripped out
(InboxOptions.store_message_text=False). PII is redacted before any model call (the quarantined reader
and the claim checks redact; images go only to the configured vision reader, as for screenshots).

Abuse: STOP / START (opt-out table), a per-sender limit (WHATSAPP_MAX_PER_HOUR, sliding hour), maximum
text and media sizes, and retried webhooks are recognised by the provider's message id.
"""
from __future__ import annotations

import base64
import re
import shutil
from urllib.parse import urlsplit
from datetime import datetime, timezone

import httpx
from loguru import logger
from sqlalchemy import delete, func, select

from agents import inbox_pipeline
from agents.inbox_pipeline import InboxOptions
from api.verify import RateLimiter
from config import settings
from database import connection
from database.models import (
    Claim, Email, Source, WhatsAppCheck, WhatsAppLink, WhatsAppLinkCode, WhatsAppOptOut, registry_url,
)
from services import input_service, shield_runtime
from shield import qr
from shield.email_parser import EmailInputError, parse_input
from shield.providers.whatsapp import (
    InboundMessage, MediaError, MetaCloudProvider, TwilioWhatsAppProvider, WhatsAppProvider, WhatsAppSendError,
)
from shield.scan import PIPELINE_VERSION
from shield.whatsapp_reply import (
    ClaimCard, actor, build_factcheck_reply, build_reply, detect_language, hash_sender, reason_keys, simple_reply,
    templates,
)

HTTP_TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests plug a fake Twilio in here
MIN_SALT_CHARS = 16
STOP_WORDS = {"STOP", "UNSUBSCRIBE"}
LINK_COMMAND = re.compile(r"^\s*LINK\s+(\d{6})\s*$", re.IGNORECASE)
START_WORDS = {"START", "UNSTOP"}
HELP_WORDS = {"HELP", "HI", "HII", "HELLO", "HEY", "MENU", "NAMASTE", "नमस्ते", "हेलो", "హాయ్", "హలో", "నమస్తే"}
INDIC_OCR = {"hi": "hin", "te": "tel"}

sender_limiter = RateLimiter(settings.WHATSAPP_MAX_PER_HOUR, noun="WhatsApp checks", window=3600)


def missing_settings() -> list[str]:
    """Names (never values) of the settings WhatsApp checks need before anything is accepted: the webhook's
    signature settings, or in poll mode the credentials that read Twilio's message list."""
    if settings.WHATSAPP_INBOUND == "poll" and settings.WHATSAPP_PROVIDER == "twilio":
        need = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM")
    else:
        need = {"twilio": ("TWILIO_AUTH_TOKEN", "PUBLIC_BASE_URL"),
                "meta": ("META_APP_SECRET", "META_ACCESS_TOKEN", "META_PHONE_NUMBER_ID", "META_VERIFY_TOKEN"),
                }[settings.WHATSAPP_PROVIDER]
    missing = [name for name in need if not getattr(settings, name)]
    if len(settings.WHATSAPP_HASH_SALT or "") < MIN_SALT_CHARS:
        missing.append("WHATSAPP_HASH_SALT")
    return missing


def reply_provider() -> WhatsAppProvider | None:
    """The provider that may send replies, or None when its credentials are missing (replies become DRY RUN)."""
    if settings.WHATSAPP_PROVIDER == "meta":
        return _meta() if settings.META_ACCESS_TOKEN and settings.META_PHONE_NUMBER_ID else None
    if settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_WHATSAPP_FROM:
        return TwilioWhatsAppProvider(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN,
                                      settings.TWILIO_WHATSAPP_FROM, transport=HTTP_TRANSPORT)
    return None


def media_provider(provider: str) -> WhatsAppProvider:
    if provider == "twilio":
        return TwilioWhatsAppProvider(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN,
                                      settings.TWILIO_WHATSAPP_FROM, transport=HTTP_TRANSPORT)
    return _meta()


def _meta() -> MetaCloudProvider:
    return MetaCloudProvider(settings.META_ACCESS_TOKEN, settings.META_PHONE_NUMBER_ID, settings.META_GRAPH_VERSION,
                             transport=HTTP_TRANSPORT)


def ocr_languages() -> set[str]:
    """Tesseract language packs on this server (empty when Tesseract is not installed)."""
    if not (settings.TESSERACT_CMD or shutil.which("tesseract")):
        return set()
    try:
        import pytesseract

        if settings.TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        return set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        return set()


# ------------------------------------------------------------------------------- storage


async def already_handled(message_id: str) -> bool:
    """True when this provider message id was already answered (used by poll mode across restarts)."""
    return await _seen(message_id)


async def _seen(message_id: str) -> bool:
    async with connection.session_factory()() as s:
        return await s.scalar(select(WhatsAppCheck.id).where(WhatsAppCheck.message_id == message_id)) is not None


async def _opted_out(sender_hash: str) -> bool:
    async with connection.session_factory()() as s:
        return await s.get(WhatsAppOptOut, sender_hash) is not None


async def _first_contact(sender_hash: str) -> bool:
    async with connection.session_factory()() as s:
        n = await s.scalar(select(func.count()).select_from(WhatsAppCheck).where(WhatsAppCheck.sender_hash == sender_hash))
        return not n


async def _set_opt_out(sender_hash: str, out: bool) -> None:
    async with connection.session_factory()() as s:
        if out and await s.get(WhatsAppOptOut, sender_hash) is None:
            s.add(WhatsAppOptOut(sender_hash=sender_hash))
        elif not out:
            await s.execute(delete(WhatsAppOptOut).where(WhatsAppOptOut.sender_hash == sender_hash))
        await s.commit()


async def _linked_user(sender_hash: str) -> str | None:
    """The FactFlow user this number is linked to, if any."""
    async with connection.session_factory()() as s:
        row = await s.get(WhatsAppLink, sender_hash)
        return row.user_id if row else None


async def _link(sender_hash: str, code: str) -> str | None:
    """Link this number to the user who created `code` (single use, unexpired). Returns that user's id."""
    async with connection.session_factory()() as s:
        row = await s.get(WhatsAppLinkCode, code)
        if row is None:
            return None
        expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        await s.delete(row)
        if expires <= datetime.now(timezone.utc):
            await s.commit()
            return None
        link = await s.get(WhatsAppLink, sender_hash)
        if link is None:
            s.add(WhatsAppLink(sender_hash=sender_hash, user_id=row.user_id))
        else:
            link.user_id = row.user_id
        await s.commit()
        return row.user_id


def _site_reply(key: str, language: str) -> str:
    return templates(language)[key].replace("{site}", (settings.FRONTEND_URL or "").rstrip("/"))


async def _record(sender_hash: str, msg: InboundMessage, input_type: str, language: str, delivery: str,
                  reply: str, email_id: str | None = None, label: str | None = None, score: int | None = None,
                  llm_state: str | None = None, user_id: str | None = None) -> None:
    async with connection.session_factory()() as s:
        s.add(WhatsAppCheck(user_id=user_id, sender_hash=sender_hash, message_id=(msg.message_id or None),
                            input_type=input_type,
                            language=language, label=label, score=score, llm_state=llm_state, email_id=email_id,
                            reply_chars=len(reply), delivery=delivery))
        await s.commit()


# ------------------------------------------------------------------------------- replies


async def deliver(msg: InboundMessage, sender_hash: str, reply: str, language: str, user_id: str | None = None) -> str:
    """Send `reply` to the sender of `msg` only. Without credentials: a DRY RUN audit entry, never a fake send."""
    who = actor(sender_hash)
    base = shield_runtime.audit()

    class _Owned:
        async def append(self, actor_, event_type, payload):
            return await base.append(actor_, event_type, payload, user_id=user_id)

    audit = _Owned()
    provider = reply_provider() if msg.provider == settings.WHATSAPP_PROVIDER else None
    if provider is None:
        await audit.append(who, "whatsapp_reply", {"delivery": "dry_run", "chars": len(reply), "language": language,
                                                   "reply": reply, "note": "DRY RUN: no provider credentials, nothing was sent"})
        logger.info(f"[{who}] WhatsApp reply not sent (DRY RUN, no provider credentials)")
        return "dry_run"
    try:
        result = await provider.send_text(msg.sender, reply)
    except WhatsAppSendError as exc:
        await audit.append(who, "whatsapp_reply", {"delivery": "failed", "chars": len(reply), "error": str(exc)})
        logger.warning(f"[{who}] WhatsApp reply failed: {exc}")
        return "failed"
    await audit.append(who, "whatsapp_reply", {"delivery": "sent", "chars": len(reply), "language": language,
                                               "provider_message_id": result.provider_message_id})
    return "sent"


def _report_url(email_id: str) -> str | None:
    """Link to the full analysis (the frontend page is built separately). Only a public https origin is linked."""
    base = (settings.FRONTEND_URL or "").rstrip("/")
    if not base.startswith("https://"):
        return None
    return f"{base}/shield/report/{email_id}"  # opens after sign-in, for the number's owner only


# ------------------------------------------------------------------------------- media


async def _image_text(msg: InboundMessage, media_url: str, mime: str, caption: str) -> tuple[str, list[str], str]:
    """(text to analyse, notices, language). Raises MediaError when the image cannot be fetched."""
    data = await media_provider(msg.provider).fetch_media(media_url, settings.WHATSAPP_MAX_MEDIA_BYTES)
    text, reader = "", ""
    try:
        read = await input_service.read_image(base64.b64encode(data).decode(), mime)
        text, reader = read.text, read.reader
    except input_service.InputError:
        pass
    codes = qr.decode(data)
    parts = [p for p in (caption, text, *(f"QR code: {c}" for c in codes)) if p]
    combined = "\n".join(parts)
    language = detect_language(combined)
    notices = []
    if reader in ("", "tesseract"):
        installed = ocr_languages()
        missing = [lang for lang, pack in INDIC_OCR.items() if pack not in installed]
        if missing and (language in missing or not text):
            notices.append("ocr_missing")
    return combined, notices, language


async def _transcribe(data: bytes, mime: str) -> str:
    """What was said in a voice note (Groq Whisper). Raises MediaError when it cannot be transcribed."""
    ext = {"audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/amr": "amr", "audio/aac": "aac",
           "audio/wav": "wav", "audio/webm": "webm"}.get(mime.split(";")[0].strip(), "ogg")
    url = settings.GROQ_BASE_URL.rstrip("/") + "/audio/transcriptions"
    try:
        async with httpx.AsyncClient(timeout=60, transport=HTTP_TRANSPORT) as http:
            resp = await http.post(url, headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                                   data={"model": settings.WHATSAPP_TRANSCRIBE_MODEL, "response_format": "json",
                                         "temperature": "0"},
                                   files={"file": (f"voice.{ext}", data, mime.split(";")[0].strip() or "audio/ogg")})
    except httpx.HTTPError as exc:
        raise MediaError(f"transcription network error: {type(exc).__name__}") from None
    if resp.status_code >= 400:
        raise MediaError(f"transcription refused ({resp.status_code})")
    return " ".join(str((resp.json() or {}).get("text") or "").split())


def _publisher_label(src: Source) -> str:
    """The name a reader recognises: the publisher's site, or for news aggregators the publisher's name."""
    host = (urlsplit(src.url or "").hostname or "").lower().removeprefix("www.")
    if not host or host.endswith(("news.google.com", "bing.com", "msn.com")):
        name = re.sub(r"[^\w .&'-]", "", src.name or "").strip()
        return name[:40] or host
    return host


async def _claim_cards(v, user_id: str | None) -> list[ClaimCard]:
    """One card per checked claim (visible first): verdict, the publishers it was checked against, and the
    verdict page link. The page is shared so the link opens for anyone the sender forwards it to; a shared
    page shows the claim, verdict and evidence, never who asked."""
    items = sorted(v.components.claims.items, key=lambda i: i.hidden)
    cards: list[ClaimCard] = []
    async with connection.session_factory()() as s:
        for item in items:
            claim = await s.get(Claim, item.autopsy_id) if item.autopsy_id else None
            if claim is None or claim.status == "withheld":
                continue
            if claim.shared_at is None:
                claim.shared_at = datetime.now(timezone.utc)
            rows = (await s.scalars(select(Source).where(Source.claim_id == claim.id))).all()
            agree = {"TRUE": ("SUPPORTS",), "FALSE": ("REFUTES",), "MISLEADING": ("SUPPORTS", "REFUTES")}.get(item.verdict, ())
            ranked = sorted(rows, key=lambda r: (r.stance not in agree, r.tier or 9, -(r.credibility or 0)))
            names: list[str] = []
            for r in ranked:
                label = _publisher_label(r)
                if label and label not in names and (r.tier or 9) <= 3:
                    names.append(label)
            cards.append(ClaimCard(verdict=item.verdict, claim=claim.claim_text or item.claim,
                                   sources=tuple(names[:3]), link=registry_url(claim.slug)))
        await s.commit()
    return cards


# --------------------------------------------------------------------------------- main


async def handle(msg: InboundMessage) -> None:
    """Check one inbound message and reply to its sender. Never raises; never logs the number or text."""
    sender_hash = hash_sender(settings.WHATSAPP_HASH_SALT, msg.sender)
    who = actor(sender_hash)
    try:
        await _handle(msg, sender_hash, who)
    except Exception as exc:  # noqa: BLE001
        logger.error(f"[{who}] WhatsApp check failed: {type(exc).__name__}")


async def _handle(msg: InboundMessage, sender_hash: str, who: str) -> None:
    user_id = await _linked_user(sender_hash)
    base = shield_runtime.audit()

    class _Owned:  # this sender's records belong to the linked user (None until linked)
        async def append(self, actor_, event_type, payload):
            return await base.append(actor_, event_type, payload, user_id=user_id)

    audit = _Owned()
    text = (msg.text or "").strip()
    language = detect_language(text)
    if msg.message_id and await _seen(msg.message_id):
        logger.info(f"[{who}] repeated webhook for a message already handled; ignored")
        return

    word = text.upper()
    if word in STOP_WORDS | START_WORDS and not msg.media:
        out = word in STOP_WORDS
        await _set_opt_out(sender_hash, out)
        await audit.append(who, "whatsapp_opt_out" if out else "whatsapp_opt_in", {})
        reply = simple_reply("stopped" if out else "started", language)
        await _record(sender_hash, msg, "command", language,
                      await deliver(msg, sender_hash, reply, language, user_id), reply, user_id=user_id)
        return
    if await _opted_out(sender_hash):
        await audit.append(who, "whatsapp_ignored", {"reason": "opted out (STOP)"})
        return
    consent = await _first_contact(sender_hash)
    tip = _site_reply("link_tip", language) if user_id is None and consent else None
    if word.strip(" !.?,") in HELP_WORDS and not msg.media:
        reply = "\n\n".join(p for p in (templates(language)["consent"] if consent else "",
                                          templates(language)["help"], tip or "") if p)
        await _record(sender_hash, msg, "command", language,
                      await deliver(msg, sender_hash, reply, language, user_id), reply, user_id=user_id)
        return
    if sender_limiter.blocked(sender_hash):
        await audit.append(who, "whatsapp_rate_limited", {"limit_per_hour": sender_limiter.per_minute})
        logger.info(f"[{who}] WhatsApp sender over the hourly limit; no reply")
        return
    sender_limiter.check(sender_hash)

    link = LINK_COMMAND.match(text) if not msg.media else None
    if link:
        linked_to = await _link(sender_hash, link.group(1))
        if linked_to:
            user_id = linked_to
            await audit.append(who, "whatsapp_linked", {})
        reply = _site_reply("linked" if linked_to else "bad_code", language)
        await _record(sender_hash, msg, "command", language,
                      await deliver(msg, sender_hash, reply, language, user_id), reply, user_id=user_id)
        return
    if user_id is None and settings.WHATSAPP_REQUIRE_LINK:
        # Not linked to an account: nothing is checked or stored, the sender is told how to link.
        reply = _site_reply("not_linked", language)
        await _record(sender_hash, msg, "command", language, await deliver(msg, sender_hash, reply, language), reply)
        return
    media = msg.media[0] if msg.media else None
    await audit.append(who, "whatsapp_received", {"message_id": msg.message_id, "chars": len(text),
                                                  "media": media.content_type if media else None})

    async def fixed(key: str, input_type: str) -> None:
        reply = simple_reply(key, language, consent)
        await _record(sender_hash, msg, input_type, language,
                      await deliver(msg, sender_hash, reply, language, user_id), reply, user_id=user_id)

    if len(text) > settings.WHATSAPP_MAX_TEXT_CHARS:
        return await fixed("too_large", "too_large")
    notices: list[str] = []
    input_type = "text"
    heard: str | None = None
    if media is not None:
        if media.content_type.startswith("audio/"):
            if not (settings.WHATSAPP_VOICE and settings.GROQ_API_KEY):
                return await fixed("voice", "voice")
            try:
                data = await media_provider(msg.provider).fetch_media(media.url, settings.WHATSAPP_MAX_MEDIA_BYTES)
                heard = await _transcribe(data, media.content_type)
            except MediaError as exc:
                logger.info(f"[{who}] WhatsApp voice note not transcribed: {exc}")
                return await fixed("too_large" if "larger" in str(exc) else "failed", "voice")
            if not heard:
                return await fixed("empty", "voice")
            text, input_type, language = heard, "voice", detect_language(heard)
            tip = _site_reply("link_tip", language) if tip else None
        elif not media.content_type.startswith("image/"):
            return await fixed("unsupported", "unsupported")
        else:
            input_type = "image"
            try:
                text, notices, language = await _image_text(msg, media.url, media.content_type, text)
            except MediaError as exc:
                logger.info(f"[{who}] WhatsApp image not fetched: {exc}")
                too_large = "larger" in str(exc)
                return await fixed("too_large" if too_large else "failed", "too_large" if too_large else "image")
            if not text:
                reply = simple_reply("no_text", language, consent)
                if notices:
                    reply += "\n" + templates(language)["ocr_missing"]
                await _record(sender_hash, msg, "image", language,
                              await deliver(msg, sender_hash, reply, language, user_id), reply, user_id=user_id)
                return
    elif not text:
        return await fixed("empty", "text")

    data = text.encode("utf-8")
    try:
        pe = parse_input(data, "whatsapp")
    except EmailInputError:
        return await fixed("too_large", "too_large")
    async with connection.session_factory()() as s:
        row = Email(user_id=user_id, source="whatsapp", sha256=pe.sha256, pipeline_version=PIPELINE_VERSION,
                    mode="full" if settings.INBOX_USE_LLM else "rules", language=language, status="processing")
        s.add(row)
        await s.commit()
        email_id = row.id
    opts = InboxOptions(source="whatsapp", language=language, use_llm=settings.INBOX_USE_LLM,
                        llm_disabled_by_server=not settings.INBOX_USE_LLM, store_message_text=False, user_id=user_id)
    verdict = await inbox_pipeline.analyze(email_id, data, opts)
    if verdict is None:
        return await fixed("failed", input_type)
    limited = verdict.llm_status.state != "ok"
    cards = await _claim_cards(verdict, user_id)
    if cards:
        reply = build_factcheck_reply(cards, verdict, language, limited=limited, consent=consent,
                                      notices=tuple(notices), heard=heard, tip=tip)
    elif verdict.overall.label == "SAFE" and reason_keys(verdict) == ["none_found"] and not limited:
        reply = "\n".join(p for p in (templates(language)["consent"] if consent else "",
                                       templates(language)["no_claim"], tip or "") if p)
    else:
        reply = build_reply(verdict, language, _report_url(email_id) if user_id else None, limited=limited,
                            consent=consent, notices=tuple(notices))
    delivery = await deliver(msg, sender_hash, reply, language, user_id)
    await _record(sender_hash, msg, input_type, language, delivery, reply, email_id=email_id,
                  label=verdict.overall.label, score=verdict.overall.score, llm_state=verdict.llm_status.state,
                  user_id=user_id)
