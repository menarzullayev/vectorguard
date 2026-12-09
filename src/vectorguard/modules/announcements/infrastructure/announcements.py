"""Jadvalli e'lonlar: DB o'qish va yozish (queries). Qoidalar application qatlamida."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import Announcement


async def list_announcements(session: AsyncSession, group_id: int) -> list[Announcement]:
    rows = await session.execute(
        select(Announcement).where(Announcement.group_id == group_id).order_by(Announcement.id)
    )
    return list(rows.scalars().all())


async def count_announcements(session: AsyncSession, group_id: int) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(Announcement).where(Announcement.group_id == group_id)
        )
        or 0
    )


async def insert_announcement(
    session: AsyncSession,
    group_id: int,
    text: str,
    interval_hours: int,
    next_run_at: datetime,
    created_by: int,
) -> Announcement:
    a = Announcement(
        group_id=group_id,
        text=text,
        interval_hours=interval_hours,
        next_run_at=next_run_at,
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
    session: AsyncSession, now: datetime
) -> list[Announcement]:
    rows = await session.execute(
        select(Announcement).where(Announcement.enabled.is_(True), Announcement.next_run_at <= now)
    )
    return list(rows.scalars().all())
