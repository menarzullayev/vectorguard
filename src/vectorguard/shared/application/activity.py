"""O'z faollik hisoblagichimiz: DAU / WAU / MAU va guruh qamrovi.

Telegram botning MAU'sini API'da bermaydi (`bot_active_users` faqat ~10k dan yuqori botlarga
ko'rinadi), shuning uchun bot bilan har bir muloqotni kunlik yozamiz.

MAU (bizning ta'rif) = oxirgi 30 kunda bot bilan muloqot qilgan noyob foydalanuvchilar:
join so'rovi, WebApp ochish, tasdiq, buyruq, tugma, shaxsiy chat, inline, botni qo'shish.
Guruhdagi oddiy xabar (`seen`) — qamrov, MAU'ga kirmaydi.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import UserActivity

log = logging.getLogger(__name__)

ACTIVE_KINDS = (
    "join",
    "webapp",
    "verified",
    "command",
    "button",
    "private",
    "inline",
    "setup",
    "guest",
)
REACH_KIND = "seen"

# Kun ichida bir xil yozuvni qayta-qayta DB'ga yubormaslik uchun (guruh xabarlari ko'p).
_cache_day: date | None = None
_cache: set[tuple[int, str, int]] = set()
_CACHE_MAX = 200_000


def today() -> date:
    return datetime.now(UTC).date()


async def record(user_id: int, kind: str, group_id: int = 0) -> None:
    """Faollikni yozadi. FAIL-OPEN: xato update oqimini to'xtatmaydi."""
    global _cache_day
    d = today()
    if _cache_day != d or len(_cache) > _CACHE_MAX:
        _cache.clear()
        _cache_day = d
    key = (user_id, kind, group_id)
    if key in _cache:
        return
    _cache.add(key)
    try:
        from vectorguard.shared.infrastructure.db import async_session_factory

        async with async_session_factory() as s:
            s.add(UserActivity(day=d, user_id=user_id, kind=kind, group_id=group_id))
            try:
                await s.commit()
            except IntegrityError:
                await s.rollback()  # bugun allaqachon yozilgan (restartdan keyin kesh bo'sh)
    except Exception:
        _cache.discard(key)
        log.warning("activity record failed kind=%s", kind, exc_info=True)


async def _distinct_users(
    session: AsyncSession, since: date, kinds: tuple[str, ...], group_id: int | None
) -> int:
    q = select(func.count(func.distinct(UserActivity.user_id))).where(
        UserActivity.day >= since, UserActivity.kind.in_(kinds)
    )
    if group_id is not None:
        q = q.where(UserActivity.group_id == group_id)
    return int(await session.scalar(q) or 0)


async def summary(session: AsyncSession, group_id: int | None = None) -> dict[str, Any]:
    """DAU/WAU/MAU (+ qamrov, tur bo'yicha 30 kun). group_id=None → butun bot."""
    t = today()
    d30 = t - timedelta(days=29)
    out: dict[str, Any] = {
        "dau": await _distinct_users(session, t, ACTIVE_KINDS, group_id),
        "wau": await _distinct_users(session, t - timedelta(days=6), ACTIVE_KINDS, group_id),
        "mau": await _distinct_users(session, d30, ACTIVE_KINDS, group_id),
        "reach_30d": await _distinct_users(session, d30, (REACH_KIND, *ACTIVE_KINDS), group_id),
    }
    q = (
        select(UserActivity.kind, func.count(func.distinct(UserActivity.user_id)))
        .where(UserActivity.day >= d30)
        .group_by(UserActivity.kind)
    )
    if group_id is not None:
        q = q.where(UserActivity.group_id == group_id)
    out["by_kind_30d"] = {k: int(n) for k, n in (await session.execute(q)).all()}
    out["total_ever"] = int(
        await session.scalar(
            select(func.count(func.distinct(UserActivity.user_id))).where(
                UserActivity.kind.in_(ACTIVE_KINDS)
            )
        )
        or 0
    )
    return out


async def top_groups(session: AsyncSession, limit: int = 10) -> list[tuple[int, int]]:
    """30 kunlik MAU bo'yicha eng faol guruhlar: [(group_id, mau)]."""
    d30 = today() - timedelta(days=29)
    rows = await session.execute(
        select(UserActivity.group_id, func.count(func.distinct(UserActivity.user_id)))
        .where(
            UserActivity.day >= d30,
            UserActivity.kind.in_(ACTIVE_KINDS),
            UserActivity.group_id != 0,
        )
        .group_by(UserActivity.group_id)
        .order_by(func.count(func.distinct(UserActivity.user_id)).desc())
        .limit(limit)
    )
    return [(int(g), int(n)) for g, n in rows.all()]


async def purge(session: AsyncSession, days: int) -> int:
    if days <= 0:
        return 0
    res = await session.execute(
        delete(UserActivity).where(UserActivity.day < today() - timedelta(days=days))
    )
    await session.commit()
    return int(getattr(res, "rowcount", 0) or 0)
