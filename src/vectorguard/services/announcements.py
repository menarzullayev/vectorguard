"""Jadvalli e'lonlar — takroriy guruh xabarlari (CRUD + muddati kelganlarni yuborish).

Har e'lon `interval_hours` soatда bir marta guruhga yuboriladi. Fon tsikli
(`_announce_loop`, app.py) har ~60s da muddati kelganlarini topib yuboradi va
keyingi vaqtни rejalashtiradi. Yuborish guruhда mavjud har qanday bot orqali.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.db.models import Announcement

log = logging.getLogger(__name__)

MAX_PER_GROUP = 10
MIN_INTERVAL_H = 1
MAX_INTERVAL_H = 24 * 30  # 30 kun


async def list_announcements(session: AsyncSession, group_id: int) -> list[Announcement]:
    rows = await session.execute(
        select(Announcement).where(Announcement.group_id == group_id).order_by(Announcement.id)
    )
    return list(rows.scalars().all())


async def count_announcements(session: AsyncSession, group_id: int) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(Announcement).where(
                Announcement.group_id == group_id
            )
        )
        or 0
    )


def clamp_interval(hours: int) -> int:
    return max(MIN_INTERVAL_H, min(MAX_INTERVAL_H, hours))


async def add_announcement(
    session: AsyncSession, group_id: int, text: str, interval_hours: int, created_by: int
) -> Announcement | None:
    """Yangi e'lon. Limit (MAX_PER_GROUP) oshsa None. Birinchi yuborish intervaldan keyin."""
    if await count_announcements(session, group_id) >= MAX_PER_GROUP:
        return None
    iv = clamp_interval(interval_hours)
    a = Announcement(
        group_id=group_id,
        text=text[:3000],
        interval_hours=iv,
        next_run_at=datetime.now(UTC) + timedelta(hours=iv),
        enabled=True,
        created_by=created_by,
    )
    session.add(a)
    await session.commit()
    return a


async def remove_announcement(session: AsyncSession, ann_id: int, group_id: int) -> bool:
    a = await session.get(Announcement, ann_id)
    if a is None or a.group_id != group_id:
        return False
    await session.delete(a)
    await session.commit()
    return True


async def toggle_announcement(session: AsyncSession, ann_id: int, group_id: int) -> bool | None:
    a = await session.get(Announcement, ann_id)
    if a is None or a.group_id != group_id:
        return None
    a.enabled = not a.enabled
    await session.commit()
    return a.enabled


async def due_announcements(
    session: AsyncSession, now: datetime | None = None
) -> list[Announcement]:
    now = now or datetime.now(UTC)
    rows = await session.execute(
        select(Announcement).where(
            Announcement.enabled.is_(True), Announcement.next_run_at <= now
        )
    )
    return list(rows.scalars().all())


def reschedule(a: Announcement, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    a.next_run_at = now + timedelta(hours=clamp_interval(a.interval_hours))
