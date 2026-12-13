"""Telethon provider: reads public channel posts through the official Telegram API.

Needs TELEGRAM_API_ID and TELEGRAM_API_HASH from my.telegram.org and a logged-in session
(the first run asks for the phone number and code in the terminal). Telegram itself has no
channel search by topic or subscriber history, so use this together with TGStat for
discovery, or to enrich channels found elsewhere. Not run against live Telegram in this repo.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

from ..models import Brief, Channel, Post
from .base import Provider


class TelegramProvider(Provider):
    name = "telegram"

    def __init__(self, session: str = "scout", post_limit: int = 50):
        from telethon import TelegramClient  # optional dependency: pip install scout[telegram]

        self.client = TelegramClient(session, int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"])
        self.post_limit = post_limit

    def search(self, brief: Brief, limit: int = 300) -> list[str]:
        return []  # Telegram has no topic search for channels; discovery comes from TGStat.

    async def _fetch(self, username: str) -> Channel | None:
        from telethon.tl.functions.channels import GetFullChannelRequest

        async with self.client:
            entity = await self.client.get_entity(username)
            full = await self.client(GetFullChannelRequest(entity))
            posts = []
            async for m in self.client.iter_messages(entity, limit=self.post_limit):
                src = None
                if m.fwd_from and getattr(m.fwd_from, "from_id", None) is not None:
                    try:
                        src_entity = await self.client.get_entity(m.fwd_from.from_id)
                        src = getattr(src_entity, "username", None)
                    except (ValueError, TypeError):
                        src = None
                posts.append(Post(id=m.id, date=m.date, text=m.message or "", views=m.views,
                                  forwards=m.forwards, forwarded_from=src))
            return Channel(
                username=username,
                title=getattr(entity, "title", username),
                description=full.full_chat.about or "",
                subscribers=full.full_chat.participants_count or 0,
                created=entity.date.date() if getattr(entity, "date", None) else None,
                posts=posts,
                source="telegram",
                fetched_at=datetime.now(timezone.utc),
            )

    def fetch(self, username: str) -> Channel | None:
        return asyncio.run(self._fetch(username))
