"""Guruh qulflari keshi (per-guruh, DB dan o'qiladi)."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import Group, Lock


class LockCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[frozenset[str], str, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> tuple[frozenset[str], str]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[2] > now:
            return entry[0], entry[1]
        locks = frozenset(
            lt
            for (lt,) in (
                await session.execute(select(Lock.lock_type).where(Lock.group_id == chat_id))
            ).all()
        )
        grp = await session.get(Group, chat_id)
        action = grp.lock_action if grp and grp.lock_action else "delete"
        self._cache[chat_id] = (locks, action, now + self._ttl)
        return locks, action

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


lock_cache = LockCache()
