"""W6 — Federation query + enforcement.

Chat aynan bitta fedga tegishli. fban = fed bo'ylab ban. Enforcement: chat fed'i +
uning obunalari (max 5, bir daraja) bo'yicha join/kirishda tekshiriladi.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import (
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
)

MAX_SUBS = 5


async def get_chat_fed(session: AsyncSession, chat_id: int) -> str | None:
    row = await session.get(FedChat, chat_id)
    return row.fed_id if row else None


async def get_fed(session: AsyncSession, fed_id: str) -> Federation | None:
    return await session.get(Federation, fed_id)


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


async def _fban_row(session: AsyncSession, fed_id: str, user_id: int) -> FedBan | None:
    return (
        (
            await session.execute(
                select(FedBan).where(FedBan.fed_id == fed_id, FedBan.user_id == user_id)
            )
        )
        .scalars()
        .first()
    )


async def enforce_check(
    session: AsyncSession, chat_id: int, user_id: int
) -> tuple[str, str | None] | None:
    """Chat fed'i + obunalarida user fbanmi? (fed_nomi, sabab) yoki None."""
    fed_id = await get_chat_fed(session, chat_id)
    if fed_id is None:
        return None
    feds = [fed_id]
    subs = (
        (await session.execute(select(FedSub.target_fed_id).where(FedSub.fed_id == fed_id)))
        .scalars()
        .all()
    )
    feds += list(subs)[:MAX_SUBS]
    for fid in feds:
        row = await _fban_row(session, fid, user_id)
        if row is not None:
            fed = await session.get(Federation, fid)
            return (fed.name if fed else fid, row.reason)
    return None


async def fed_stats(session: AsyncSession, fed_id: str) -> tuple[int, int, int]:
    """(chatlar soni, banlar soni, obunalar soni)."""
    from sqlalchemy import func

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
