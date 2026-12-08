"""Default-deny outbound network for the whole backend, enforced below every caller.

Every httpx client the server creates (the model SDK, Gmail, Google sign-in, the news and fact-check searches)
gets a transport that refuses any host not on EGRESS_ALLOWED_HOSTS. Nothing a model writes and no email content
can widen it: the list lives in the server's configuration, and the check runs in the network layer, after every
caller has decided where to go.

The one deliberate exception is services/safe_fetch.py, which opens a link a person asked to check. It brings
its own transport and its own guard: every address it resolves must be public (no private, loopback or cloud
metadata networks), every redirect is checked again, and the download is capped.

EGRESS_MODE: "enforce" (default) refuses; "log" only reports what would be refused; "off" disables the guard.
"""
from __future__ import annotations

from urllib.parse import urlparse

import httpx
from loguru import logger

from config import settings

_installed = False


class EgressBlocked(httpx.ConnectError):
    """The destination is not on the outbound allow-list. A ConnectError, so callers treat it as a network failure."""


def allowed_hosts() -> tuple[set[str], tuple[str, ...]]:
    items = [h.strip().lower() for h in settings.EGRESS_ALLOWED_HOSTS.split(",") if h.strip()]
    for url in (settings.KEEP_ALIVE_URL, settings.BACKEND_URL, settings.FRONTEND_URL, settings.GROQ_BASE_URL):
        host = urlparse(url or "").hostname
        if host:
            items.append(host.lower())
    return {h for h in items if not h.startswith(".")}, tuple(h for h in items if h.startswith("."))


def host_allowed(host: str) -> bool:
    host = (host or "").lower().rstrip(".")
    exact, suffixes = allowed_hosts()
    return host in exact or any(host.endswith(s) for s in suffixes) or host in ("localhost", "127.0.0.1", "testserver")


class GuardedTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport | None = None):
        self._inner = inner or httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if not host_allowed(host):
            if settings.EGRESS_MODE == "enforce":
                logger.warning(f"egress blocked: {host}")
                raise EgressBlocked(f"Outbound connection to {host} is not allowed", request=request)
            logger.warning(f"egress would be blocked (log mode): {host}")
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def install() -> None:
    """Make every httpx.AsyncClient created without its own transport use the guarded one."""
    global _installed
    if _installed or settings.EGRESS_MODE == "off":
        return
    original = httpx.AsyncClient.__init__

    def guarded_init(self, *args, **kwargs):
        if kwargs.get("transport") is None and not kwargs.get("mounts") and not kwargs.get("app"):
            inner = httpx.AsyncHTTPTransport(verify=kwargs.get("verify", True), http2=kwargs.get("http2", False),
                                             limits=kwargs.get("limits", httpx.Limits(max_connections=100,
                                                                                      max_keepalive_connections=20)))
            kwargs["transport"] = GuardedTransport(inner)
        original(self, *args, **kwargs)

    httpx.AsyncClient.__init__ = guarded_init
    _installed = True
    logger.info(f"egress guard installed ({settings.EGRESS_MODE})")
