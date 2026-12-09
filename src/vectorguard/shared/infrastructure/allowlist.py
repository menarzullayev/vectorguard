"""Kanal oq ro'yxati: DB kesh (per-guruh TTL). Shu bitta obyekt — boshqa import yo'li yo'q.

origin_channel_id() (xabar qaysi kanaldan kelgani) application qatlamida; bu yerga id
argument bo'lib keladi.
"""

from __future__ import annotations

import time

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


async def is_allowed_origin(session: AsyncSession, chat_id: int, origin_id: int | None) -> bool:
    """origin_id (kanal) shu guruhning oq ro'yxatidami. origin_id None bo'lsa — yo'q."""
    if origin_id is None:
        return False
    return origin_id in await allowed_channel_cache.get(session, chat_id)
