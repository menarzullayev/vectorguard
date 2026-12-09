"""Kanal oq ro'yxati — oq ro'yxatdagi kanalning post/forwardlari antiad/link/lock filtridan OZOD.

Per-guruh TTL kesh (approval.py uslubi). origin_channel_id() xabar qaysi kanaldan
kelganini (kanal nomidan post YOKI forward) aniqlaydi.
"""

from __future__ import annotations

import time
from typing import Any

from aiogram.types import Chat, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import AllowedChannel


class AllowedChannelCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[frozenset[int], float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> frozenset[int]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        ids = frozenset(
            cid
            for (cid,) in (
                await session.execute(
                    select(AllowedChannel.chat_id).where(AllowedChannel.group_id == chat_id)
                )
            ).all()
        )
        self._cache[chat_id] = (ids, now + self._ttl)
        return ids

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


allowed_channel_cache = AllowedChannelCache()


def origin_channel_id(msg: Message) -> int | None:
    """Xabar qaysi kanal nomidan/forward'idan kelganini qaytaradi (yo'q bo'lsa None).

    (1) sender_chat — "kanal nomidan yozish" (anonim admin bo'lsa sender_chat==chat, uni EMAS);
    (2) forward_from_chat / forward_origin.chat — kanaldan forward qilingan xabar.
    """
    sc: Chat | None = getattr(msg, "sender_chat", None)
    if sc is not None and sc.id != msg.chat.id:
        return sc.id
    ffc: Chat | None = getattr(msg, "forward_from_chat", None)
    if ffc is not None:
        return ffc.id
    fo: Any = getattr(msg, "forward_origin", None)
    ch: Chat | None = getattr(fo, "chat", None) if fo is not None else None
    if ch is not None:
        return ch.id
    return None


async def is_allowed_origin(session: AsyncSession, msg: Message) -> bool:
    """Xabar oq ro'yxatdagi kanaldan (post yoki forward) kelganmi."""
    oc = origin_channel_id(msg)
    if oc is None:
        return False
    return oc in await allowed_channel_cache.get(session, msg.chat.id)
