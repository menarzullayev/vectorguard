"""W9 dashboard: DB va Telegram o'qishlari (7 kun, hodisalar, admin guruhlar, a'zolar soni)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.methods.base import TelegramMethod
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.domain.widgets import EV_CAP, GL_CAP
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest, ModLog

log = logging.getLogger(__name__)


class SendWidget(TelegramMethod[Message]):
    __returning__ = Message
    __api_method__ = "sendWidget"

    chat_id: int
    html: str
    allow_queries: bool | None = None
    width: int | None = None
    height: int | None = None
    public_data: str | None = None
    chat_data: str | None = None


class AnswerWidgetQuery(TelegramMethod[bool]):
    __returning__ = bool
    __api_method__ = "answerWidgetQuery"

    widget_query_id: str
    data: str | None = None


async def _daily_7d(session: AsyncSession, group_id: int) -> list[int]:
    try:
        start = (datetime.now(UTC) - timedelta(days=6)).date()
        rows = await session.execute(
            select(func.date(JoinRequest.created_at), func.count())
            .where(
                JoinRequest.group_id == group_id,
                JoinRequest.status == "approved",
                func.date(JoinRequest.created_at) >= start.isoformat(),
            )
            .group_by(func.date(JoinRequest.created_at))
        )
        m = {str(d): int(c) for d, c in rows.all()}
        return [m.get((start + timedelta(days=i)).isoformat(), 0) for i in range(7)]
    except Exception:
        return [0] * 7


async def _recent_events(session: AsyncSession, group_id: int) -> list[list[str]]:
    """So'nggi moderatsiya hodisalari: [[action, target_oxiri, 'MM-DD HH:MM'], ...]."""
    try:
        rows = await session.execute(
            select(ModLog.action, ModLog.target_id, ModLog.created_at)
            .where(ModLog.group_id == group_id)
            .order_by(ModLog.id.desc())
            .limit(EV_CAP)
        )
        out: list[list[str]] = []
        for action, tid, ts in rows.all():
            if hasattr(ts, "strftime"):
                tstr = ts.strftime("%m-%d %H:%M")
            else:
                tstr = str(ts)[5:16] if ts else ""
            out.append([str(action)[:12], (str(tid)[-6:] if tid else ""), tstr])
        return out
    except Exception:
        return []


async def _admin_group_list(session: AsyncSession, bot: Bot, uid: int) -> list[list[str]]:
    out: list[list[str]] = []
    try:
        res = await session.execute(select(Group).where(Group.bot_present.is_(True)))
        for g in res.scalars().all():
            try:
                m = await bot.get_chat_member(g.id, uid)
            except Exception:
                log.debug("widget member check failed group=%s", g.id, exc_info=True)
                continue
            if m.status in ("administrator", "creator"):
                out.append([str(g.id), (g.title or "")[:14]])
                if len(out) >= GL_CAP:
                    break
    except Exception:
        log.debug("widget admin group list failed", exc_info=True)
    return out


async def _member_count(bot: Bot, group_id: int) -> int:
    try:
        return int(await bot.get_chat_member_count(group_id))
    except Exception:
        return 0
