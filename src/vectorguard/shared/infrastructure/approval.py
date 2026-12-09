"""W7 — Approved users: kontent enforcement'dan (blocklist/lock/link) ozod, per-guruh TTL kesh."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import ApprovedUser


class ApprovedCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[frozenset[int], float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> frozenset[int]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        ids = frozenset(
            uid
            for (uid,) in (
                await session.execute(
                    select(ApprovedUser.user_id).where(ApprovedUser.group_id == chat_id)
                )
            ).all()
        )
        self._cache[chat_id] = (ids, now + self._ttl)
        return ids

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


approved_cache = ApprovedCache()
