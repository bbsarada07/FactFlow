"""WhatsApp poll mode (WHATSAPP_INBOUND=poll): ask Twilio for new inbound messages every few seconds.

For accounts where Twilio cannot call our webhook (the trial sandbox). Every message goes through the same
whatsapp_service.handle as a webhook would, so checks, limits, STOP/START and privacy rules are identical.
Messages are answered once: by id in this process, and by the WhatsAppCheck record across restarts. After a
restart only messages from the last WHATSAPP_POLL_LOOKBACK_SECONDS are considered, so old ones are not replayed.
The sandbox's own "join <code>" messages are Twilio's business and are skipped.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from loguru import logger

from config import settings
from services import whatsapp_service
from shield.providers.whatsapp import InboundMessage, WhatsAppPollError

MAX_REMEMBERED = 500
MAX_BACKOFF_SECONDS = 60


def is_sandbox_join(msg: InboundMessage) -> bool:
    return (msg.text or "").strip().lower().startswith("join ") and not msg.media


class Poller:
    def __init__(self) -> None:
        self.since = datetime.now(timezone.utc) - timedelta(seconds=settings.WHATSAPP_POLL_LOOKBACK_SECONDS)
        self.taken: dict[str, None] = {}  # insertion-ordered set of message ids already started
        self.tasks: set[asyncio.Task] = set()

    async def tick(self) -> int:
        """One poll: start a check for each new message. Returns how many were started."""
        provider = whatsapp_service.reply_provider()
        if provider is None or not hasattr(provider, "list_inbound"):
            return 0
        started = 0
        for msg in await provider.list_inbound(self.since):
            if not msg.message_id or msg.message_id in self.taken:
                continue
            self.taken[msg.message_id] = None
            if is_sandbox_join(msg) or await whatsapp_service.already_handled(msg.message_id):
                continue
            task = asyncio.create_task(whatsapp_service.handle(msg))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
            started += 1
        while len(self.taken) > MAX_REMEMBERED:
            self.taken.pop(next(iter(self.taken)))
        return started


async def poll_forever() -> None:
    poller, failures = Poller(), 0
    logger.info(f"WhatsApp poll mode on: checking Twilio every {settings.WHATSAPP_POLL_SECONDS:g}s")
    while True:
        try:
            await poller.tick()
            failures = 0
        except asyncio.CancelledError:
            raise
        except WhatsAppPollError as exc:
            failures += 1
            if failures in (1, 10) or failures % 100 == 0:
                logger.warning(f"WhatsApp poll failed ({exc}); retrying")
        except Exception as exc:  # noqa: BLE001 - the loop must survive anything
            failures += 1
            logger.error(f"WhatsApp poll error ({type(exc).__name__}); retrying")
        delay = settings.WHATSAPP_POLL_SECONDS * (2 ** min(failures, 4)) if failures else settings.WHATSAPP_POLL_SECONDS
        await asyncio.sleep(min(delay, MAX_BACKOFF_SECONDS))
