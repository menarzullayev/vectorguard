"""Federation DB o'qishlari (queries)."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import (
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
)


async def get_chat_fed(session: AsyncSession, chat_id: int) -> str | None:
    row = await session.get(FedChat, chat_id)
    return row.fed_id if row else None


async def get_fed(session: AsyncSession, fed_id: str) -> Federation | None:
    return await session.get(Federation, fed_id)


async def sub_fed_ids(session: AsyncSession, fed_id: str) -> list[str]:
    rows = await session.execute(select(FedSub.target_fed_id).where(FedSub.fed_id == fed_id))
    return list(rows.scalars().all())


async def is_fed_admin(session: AsyncSession, fed_id: str, user_id: int) -> bool:
    fed = await session.get(Federation, fed_id)
    if fed is not None and fed.owner_user_id == user_id:
        return True
    r = (
        (
            await session.execute(
                select(FedAdmin).where(FedAdmin.fed_id == fed_id, FedAdmin.user_id == user_id)
            )
        )
        .scalars()
        .first()
    )
    return r is not None


async def banned_in(
    session: AsyncSession, fed_ids: Sequence[str], user_id: int
) -> dict[str, str | None]:
    """fed_id -> sabab: user shu fedlarda fban qilingan bo'lsa (ro'yxat tartibisiz)."""
    if not fed_ids:
        return {}
    rows = await session.execute(
        select(FedBan).where(FedBan.fed_id.in_(list(fed_ids)), FedBan.user_id == user_id)
    )
    return {row.fed_id: row.reason for row in rows.scalars().all()}


async def fed_stats(session: AsyncSession, fed_id: str) -> tuple[int, int, int]:
    """(chatlar soni, banlar soni, obunalar soni)."""
    chats = await session.scalar(
        select(func.count()).select_from(FedChat).where(FedChat.fed_id == fed_id)
    )
    bans = await session.scalar(
        select(func.count()).select_from(FedBan).where(FedBan.fed_id == fed_id)
    )
    subs = await session.scalar(
        select(func.count()).select_from(FedSub).where(FedSub.fed_id == fed_id)
    )
    return (chats or 0, bans or 0, subs or 0)
