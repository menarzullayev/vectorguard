"""Guruh qulflari keshi (per-guruh, DB dan o'qiladi)."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import Group, Lock

# Per-lock override: (action|None, reason|None). None action = Group.lock_action.
_Detail = dict[str, tuple[str | None, str | None]]
_Entry = tuple[frozenset[str], str, _Detail, float]


class LockCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, _Entry] = {}

    async def _load(self, session: AsyncSession, chat_id: int, now: float) -> _Entry:
        rows = (
            await session.execute(
                select(Lock.lock_type, Lock.action, Lock.reason).where(Lock.group_id == chat_id)
            )
        ).all()
        locks = frozenset(lt for (lt, _a, _r) in rows)
        detail: _Detail = {lt: (a, r) for (lt, a, r) in rows}
        grp = await session.get(Group, chat_id)
        action = grp.lock_action if grp and grp.lock_action else "delete"
        entry: _Entry = (locks, action, detail, now + self._ttl)
        self._cache[chat_id] = entry
        return entry

    async def _entry(self, session: AsyncSession, chat_id: int) -> _Entry:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[3] > now:
            return entry
        return await self._load(session, chat_id, now)

    async def get(self, session: AsyncSession, chat_id: int) -> tuple[frozenset[str], str]:
        entry = await self._entry(session, chat_id)
        return entry[0], entry[1]

    async def detail(
        self, session: AsyncSession, chat_id: int, lock_type: str
    ) -> tuple[str | None, str | None]:
        """Shu qulf turi uchun (action_override, reason) — yo'q bo'lsa (None, None)."""
        entry = await self._entry(session, chat_id)
        return entry[2].get(lock_type, (None, None))

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


lock_cache = LockCache()
