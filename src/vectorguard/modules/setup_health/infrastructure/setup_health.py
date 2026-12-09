"""setup_health o'qishlari: Telegram a'zolik (get_chat_member) va DB (DM orqali qo'shilganlar)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import JoinRequest


async def member_status_and_flags(
    bot: Bot, chat_id: int, attrs: Sequence[str]
) -> tuple[str, dict[str, bool]]:
    member = await bot.get_chat_member(chat_id, bot.id)
    return member.status, {attr: bool(getattr(member, attr, False)) for attr in attrs}


async def dm_joins_since(session: AsyncSession, chat_id: int, since: datetime) -> int:
    n = await session.scalar(
        select(func.count())
        .select_from(JoinRequest)
        .where(
            JoinRequest.group_id == chat_id,
            JoinRequest.source == "dm",
            JoinRequest.created_at >= since,
        )
    )
    return int(n or 0)
