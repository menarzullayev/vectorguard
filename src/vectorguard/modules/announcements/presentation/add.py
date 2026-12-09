"""Yangi e'lon qo'shish: limit tekshiruvi (application) + yozish (infrastructure)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.announcements.application.announcements import (
    accepts_new,
    clamp_interval,
    next_run,
    stored_text,
)
from vectorguard.modules.announcements.infrastructure.announcements import (
    count_announcements,
    insert_announcement,
)
from vectorguard.shared.infrastructure.db.models import Announcement


async def add_announcement(
    session: AsyncSession, group_id: int, text: str, interval_hours: int, created_by: int
) -> Announcement | None:
    """Yangi e'lon. Limit oshsa None. Birinchi yuborish intervaldan keyin."""
    if not accepts_new(await count_announcements(session, group_id)):
        return None
    iv = clamp_interval(interval_hours)
    return await insert_announcement(
        session, group_id, stored_text(text), iv, next_run(iv), created_by
    )
