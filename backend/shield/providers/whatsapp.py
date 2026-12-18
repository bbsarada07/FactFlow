"""WhatsApp providers (Phase 5A): Twilio and the Meta WhatsApp Cloud API, behind one interface.

Inbound: webhook signatures are checked with a constant-time compare, then the form or JSON is parsed
into an InboundMessage. Outbound: exactly one kind of request exists, a text reply to the sender of an
inbound message through the provider's REST API (services/whatsapp_service.py decides when). Nothing
else is ever sent. Polling (WHATSAPP_INBOUND=poll) adds one read: the list of recent inbound messages. Pure apart from httpx: credentials are passed in, no config or database imports.

The sender's phone number lives only in memory (InboundMessage.sender is hidden from repr); callers
store and log a salted hash of it instead.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

import httpx

TWILIO_API = "https://api.twilio.com/2010-04-01"
TWILIO_MEDIA_HOSTS = ("api.twilio.com",)
TWILIO_MEDIA_REDIRECT_SUFFIXES = (".twilio.com", ".twiliocdn.com")  # media URLs redirect to Twilio's CDN
META_GRAPH = "https://graph.facebook.com"
META_MEDIA_SUFFIXES = (".fbsbx.com", ".whatsapp.net", ".fbcdn.net")  # where GET /{media-id} points
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
DEFAULT_PORTS = {"https": 443, "http": 80}


class WhatsAppSendError(Exception):
    """The provider refused or could not take the reply (the caller records delivery=failed)."""


class MediaError(Exception):
    """The media could not be fetched safely (wrong host, too large, or a network error)."""


class WhatsAppPollError(Exception):
    """The provider's message list could not be read (network error or refusal)."""


# ------------------------------------------------------------------------------ signatures


def _values(params: Mapping[str, str | Sequence[str]], name: str) -> list[str]:
    value = params[name]
    return [value] if isinstance(value, str) else list(value)


def twilio_signature(auth_token: str, url: str, params: Mapping[str, str | Sequence[str]]) -> str:
    """X-Twilio-Signature: base64(HMAC-SHA1(auth token, full URL + every param name and value)), with
    names sorted and, for a repeated name, its values sorted (duplicates once), as Twilio's own validator."""
    s = url
    for name in sorted(set(params)):
        for value in sorted(set(_values(params, name))):
            s += name + value
    return base64.b64encode(hmac.new(auth_token.encode(), s.encode("utf-8"), hashlib.sha1).digest()).decode()


def _with_and_without_port(url: str) -> list[str]:
    parts = urlsplit(url)
    default = DEFAULT_PORTS.get(parts.scheme)
    host = parts.hostname or ""
    bare = urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))
    ported = urlunsplit((parts.scheme, f"{host}:{parts.port or default}", parts.path, parts.query, parts.fragment))
    return [url, bare, ported] if default or parts.port else [url]


def twilio_signature_valid(auth_token: str, url: str, params: Mapping[str, str | Sequence[str]],
                           header: str | None) -> bool:
    """Constant-time check of X-Twilio-Signature. Like Twilio's validator, the URL is tried as given,
    without its port and with the default port. A missing header or token is never valid."""
    if not header or not auth_token:
        return False
    ok = False
    for candidate in dict.fromkeys(_with_and_without_port(url)):
        ok |= hmac.compare_digest(twilio_signature(auth_token, candidate, params).encode(), header.strip().encode())
    return ok


def meta_signature_valid(app_secret: str, body: bytes, header: str | None) -> bool:
    """Constant-time check of Meta's X-Hub-Signature-256: "sha256=" + hex HMAC-SHA256(app secret, raw body)."""
    if not header or not app_secret or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.strip().encode())


# --------------------------------------------------------------------------------- parsing


@dataclass(frozen=True)
class InboundMedia:
    url: str = field(repr=False)
    content_type: str


@dataclass(frozen=True)
class InboundMessage:
    """One message a person sent to the FactFlow WhatsApp number. `sender` and `text` are hidden from
    repr so a stray log line cannot leak them."""

    provider: str
    message_id: str
    sender: str = field(repr=False)  # E.164, e.g. +919876543210; memory only
    text: str = field(default="", repr=False)
    media: tuple[InboundMedia, ...] = ()


def _strip_channel(address: str) -> str:
    return address.split(":", 1)[1] if address.lower().startswith("whatsapp:") else address


def parse_twilio(params: Mapping[str, str | Sequence[str]]) -> InboundMessage:
    """Twilio's webhook form (MessageSid, From=whatsapp:+91..., Body, NumMedia, MediaUrlN, MediaContentTypeN)."""
    def first(name: str) -> str:
        return _values(params, name)[0] if name in params and _values(params, name) else ""

    try:
        count = max(0, min(int(first("NumMedia") or 0), 10))
    except ValueError:
        count = 0
    media = tuple(InboundMedia(first(f"MediaUrl{i}"), first(f"MediaContentType{i}").lower())
                  for i in range(count) if first(f"MediaUrl{i}"))
    return InboundMessage(provider="twilio", message_id=first("MessageSid") or first("SmsMessageSid"),
                          sender=_strip_channel(first("From")), text=first("Body"), media=media)


def parse_meta(payload: dict) -> list[InboundMessage]:
    """Meta Cloud API webhook JSON (entry[].changes[].value.messages[]). Media arrive as ids, not URLs;
    `url` holds the media id; MetaCloudProvider.fetch_media resolves and downloads it."""
    out = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for m in (change.get("value") or {}).get("messages") or []:
                kind = m.get("type", "")
                media: tuple[InboundMedia, ...] = ()
                if kind in ("image", "audio", "video", "document"):
                    obj = m.get(kind) or {}
                    media = (InboundMedia(str(obj.get("id", "")), str(obj.get("mime_type", kind)).lower()),)
                sender = str(m.get("from", ""))
                out.append(InboundMessage(provider="meta", message_id=str(m.get("id", "")),
                                          sender=sender if sender.startswith("+") else f"+{sender}",
                                          text=str((m.get("text") or {}).get("body", "")), media=media))
    return out


# ------------------------------------------------------------------------------- providers


@dataclass(frozen=True)
class SendResult:
    provider_message_id: str | None


class WhatsAppProvider(ABC):
    """Replies to the person who wrote, and fetches the media they sent. Nothing else."""

    name: str

    @abstractmethod
    async def send_text(self, to: str, body: str) -> SendResult:
        """Send one text message to `to` (the sender of the message being answered)."""

    @abstractmethod
    async def fetch_media(self, url: str, max_bytes: int) -> bytes:
        """The bytes of one inbound media item, refusing anything over `max_bytes`."""


async def _read_limited(resp: httpx.Response, max_bytes: int) -> bytes:
    declared = resp.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise MediaError("media is larger than the limit")
    data = bytearray()
    async for chunk in resp.aiter_bytes():
        data += chunk
        if len(data) > max_bytes:
            raise MediaError("media is larger than the limit")
    return bytes(data)


def _twilio_error(resp: httpx.Response) -> str:
    """Twilio's error code and message for the logs (e.g. 21654 on trial accounts that only allow templates)."""
    try:
        body = resp.json() or {}
    except ValueError:
        return ""
    return f" (code {body.get('code')}: {str(body.get('message') or '')[:120]})" if body.get("code") else ""


class TwilioWhatsAppProvider(WhatsAppProvider):
    name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, from_number: str,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.account_sid, self.auth_token = account_sid, auth_token
        self.from_number = _strip_channel(from_number)
        self.transport = transport

    async def send_text(self, to: str, body: str) -> SendResult:
        url = f"{TWILIO_API}/Accounts/{self.account_sid}/Messages.json"
        form = {"From": f"whatsapp:{self.from_number}", "To": f"whatsapp:{_strip_channel(to)}", "Body": body}
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT, trust_env=False) as http:
                resp = await http.post(url, data=form, auth=(self.account_sid, self.auth_token))
        except httpx.HTTPError as exc:
            raise WhatsAppSendError(f"network error: {type(exc).__name__}") from None
        if resp.status_code >= 400:
            raise WhatsAppSendError(f"Twilio answered {resp.status_code}{_twilio_error(resp)}")
        return SendResult((resp.json() or {}).get("sid"))

    async def list_inbound(self, since: datetime, page_size: int = 20) -> list[InboundMessage]:
        """Inbound WhatsApp messages to our number sent at or after `since`, oldest first (poll mode).
        Media are listed from each message's Media subresource; their URLs stay on api.twilio.com."""
        base = f"{TWILIO_API}/Accounts/{self.account_sid}"
        auth = (self.account_sid, self.auth_token)
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT, trust_env=False) as http:
                resp = await http.get(f"{base}/Messages.json", auth=auth,
                                      params={"To": f"whatsapp:{self.from_number}", "PageSize": page_size})
                if resp.status_code >= 400:
                    raise WhatsAppPollError(f"Twilio answered {resp.status_code}")
                out = []
                for m in (resp.json() or {}).get("messages") or []:
                    if m.get("direction") != "inbound" or not m.get("sid"):
                        continue
                    try:
                        sent = parsedate_to_datetime(m.get("date_created") or m.get("date_sent") or "")
                    except (TypeError, ValueError):
                        continue
                    if sent < since:
                        continue
                    media: tuple[InboundMedia, ...] = ()
                    if int(m.get("num_media") or 0) > 0:
                        listed = await http.get(f"{base}/Messages/{m['sid']}/Media.json", auth=auth)
                        if listed.status_code < 400:
                            media = tuple(
                                InboundMedia("https://api.twilio.com" + item["uri"].removesuffix(".json"),
                                             str(item.get("content_type") or "").lower())
                                for item in (listed.json() or {}).get("media_list") or []
                                if str(item.get("uri") or "").startswith("/2010-04-01/Accounts/"))
                    out.append((sent, InboundMessage(provider="twilio", message_id=m["sid"],
                                                     sender=_strip_channel(m.get("from") or ""),
                                                     text=m.get("body") or "", media=media)))
        except httpx.HTTPError as exc:
            raise WhatsAppPollError(f"network error: {type(exc).__name__}") from None
        except ValueError:
            raise WhatsAppPollError("unreadable answer") from None
        return [msg for _, msg in sorted(out, key=lambda pair: pair[0])]

    async def fetch_media(self, url: str, max_bytes: int) -> bytes:
        """Twilio media URLs need the account credentials and redirect to Twilio's CDN. Only https URLs on
        api.twilio.com are fetched, and a redirect is followed only to another Twilio host (no SSRF)."""
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in TWILIO_MEDIA_HOSTS:
            raise MediaError("media URL is not a Twilio media URL")
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT, trust_env=False) as http:
                for hop in range(3):
                    auth = (self.account_sid, self.auth_token) if hop == 0 else None
                    async with http.stream("GET", url, auth=auth) as resp:
                        if resp.is_redirect:
                            nxt = urlsplit(str(resp.next_request.url) if resp.next_request else resp.headers.get("location", ""))
                            host = nxt.hostname or ""
                            if nxt.scheme != "https" or not (host in TWILIO_MEDIA_HOSTS or host.endswith(TWILIO_MEDIA_REDIRECT_SUFFIXES)):
                                raise MediaError("media redirect leaves Twilio")
                            url = urlunsplit(nxt)
                            continue
                        if resp.status_code >= 400:
                            raise MediaError(f"Twilio answered {resp.status_code}")
                        return await _read_limited(resp, max_bytes)
        except httpx.HTTPError as exc:
            raise MediaError(f"network error: {type(exc).__name__}") from None
        raise MediaError("too many redirects")


class MetaCloudProvider(WhatsAppProvider):
    """The Meta WhatsApp Cloud API: replies go to POST /{phone-number-id}/messages; inbound media arrive as ids,
    resolved with GET /{media-id} to a short-lived URL on Meta's CDN and downloaded with the same token."""

    name = "meta"

    def __init__(self, access_token: str, phone_number_id: str, graph_version: str = "v23.0",
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.access_token, self.phone_number_id = access_token, phone_number_id
        self.base = f"{META_GRAPH}/{graph_version.strip('/')}"
        self.transport = transport

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    async def send_text(self, to: str, body: str) -> SendResult:
        digits = "".join(ch for ch in _strip_channel(to) if ch.isdigit())
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": digits, "type": "text",
                   "text": {"preview_url": True, "body": body}}
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT, trust_env=False) as http:
                resp = await http.post(f"{self.base}/{self.phone_number_id}/messages", json=payload, headers=self._auth())
        except httpx.HTTPError as exc:
            raise WhatsAppSendError(f"network error: {type(exc).__name__}") from None
        if resp.status_code >= 400:
            raise WhatsAppSendError(f"Meta answered {resp.status_code}{_meta_error(resp)}")
        try:
            sent = (resp.json() or {}).get("messages") or [{}]
        except ValueError:
            sent = [{}]
        return SendResult(sent[0].get("id"))

    async def fetch_media(self, url: str, max_bytes: int) -> bytes:
        """`url` is the media id from the webhook. Only a numeric id is looked up, and only an https URL on
        Meta's CDN hosts is downloaded; redirects are not followed (no SSRF)."""
        media_id = url.strip()
        if not media_id.isdigit():
            raise MediaError("not a Meta media id")
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT, trust_env=False) as http:
                info = await http.get(f"{self.base}/{media_id}", headers=self._auth())
                if info.status_code >= 400:
                    raise MediaError(f"Meta answered {info.status_code}{_meta_error(info)}")
                meta = info.json() or {}
                size = meta.get("file_size")
                if isinstance(size, int) and size > max_bytes:
                    raise MediaError("media is larger than the limit")
                parts = urlsplit(str(meta.get("url") or ""))
                if parts.scheme != "https" or not (parts.hostname or "").endswith(META_MEDIA_SUFFIXES):
                    raise MediaError("media URL is not on Meta's CDN")
                async with http.stream("GET", urlunsplit(parts), headers=self._auth()) as resp:
                    if resp.status_code >= 400:
                        raise MediaError(f"Meta CDN answered {resp.status_code}")
                    return await _read_limited(resp, max_bytes)
        except httpx.HTTPError as exc:
            raise MediaError(f"network error: {type(exc).__name__}") from None
        except ValueError:
            raise MediaError("unreadable answer") from None


def _meta_error(resp: httpx.Response) -> str:
    """Meta's error code and short message for the logs (never the request, the token or the recipient)."""
    try:
        err = (resp.json() or {}).get("error") or {}
    except ValueError:
        return ""
    code = err.get("code")
    msg = str(err.get("message") or "")[:120]
    return f" (code {code}: {msg})" if code else ""


def meta_verify_challenge(verify_token: str, mode: str | None, token: str | None, challenge: str | None) -> str | None:
    """Meta's webhook handshake: GET ?hub.mode=subscribe&hub.verify_token=...&hub.challenge=... must echo the
    challenge when the token matches (constant-time). None means refuse."""
    if mode != "subscribe" or not verify_token or not token or challenge is None:
        return None
    if not hmac.compare_digest(verify_token.encode(), token.encode()):
        return None
    return challenge if challenge.isdigit() and len(challenge) <= 64 else None
