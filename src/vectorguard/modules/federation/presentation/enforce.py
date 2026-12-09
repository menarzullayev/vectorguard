"""Federation enforcement: chat fed'i + obunalarida user fbanmi? (presentation: DB + qoida birlashtiriladi).

Boshqa feature'lar (join_request, membership, verification) shu funksiyani chaqiradi — named exception.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.federation.application.federation import enforcement_order
from vectorguard.modules.federation.infrastructure.federation import (
    banned_in,
    get_chat_fed,
    get_fed,
    sub_fed_ids,
)


async def enforce_check(
    session: AsyncSession, chat_id: int, user_id: int
) -> tuple[str, str | None] | None:
    """(fed_nomi, sabab) yoki None: tartib bo'yicha birinchi fban topilgan fed."""
    fed_id = await get_chat_fed(session, chat_id)
    subs = await sub_fed_ids(session, fed_id) if fed_id is not None else []
    order = enforcement_order(fed_id, subs)
    bans = await banned_in(session, order, user_id)
    for fid in order:
        if fid in bans:
            fed = await get_fed(session, fid)
            return (fed.name if fed else fid, bans[fid])
    return None
