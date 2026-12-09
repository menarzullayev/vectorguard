"""Kengaytirilgan statistika (extended_stats)."""

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.verification.infrastructure.verification import (
    resolve_request,
    store_join_request,
    upsert_group,
)
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.db.models import ModLog

GID = -1004000


async def _req(session: AsyncSession, uid: int, status: str, slide: int | None = None):
    await upsert_group(session, chat_id=GID, title="T")
    r = await store_join_request(
        session,
        group_id=GID,
        bot_id=1,
        user_id=uid,
        username=None,
        full_name="U",
        query_id=f"q{uid}",
        nonce=f"n{uid}",
    )
    await resolve_request(session, r, status=status, slide_ms=slide)


async def test_extended_stats(session: AsyncSession):
    await _req(session, 1, "approved", 500)
    await _req(session, 2, "approved", 700)
    await _req(session, 3, "declined")
    await _req(session, 4, "timeout")
    session.add(ModLog(group_id=GID, actor_id=1, target_id=9, action="ban", reason=None))
    session.add(ModLog(group_id=GID, actor_id=1, target_id=9, action="warn", reason=None))
    session.add(ModLog(group_id=GID, actor_id=1, target_id=9, action="tmute", reason=None))
    await session.commit()

    s = await extended_stats(session, GID)
    assert s["total"] == 4
    assert s["approved"] == 2
    assert s["bots_stopped"] == 2  # declined + timeout
    assert s["conversion"] == 50  # 2 approved / 4 resolved
    assert s["avg_slide"] == 600  # (500+700)/2
    assert s["bans"] == 1
    assert s["mutes"] == 1  # tmute
    assert s["warns"] == 1


async def test_extended_stats_empty(session: AsyncSession):
    s = await extended_stats(session, -999999)
    assert s["total"] == 0
    assert s["conversion"] == 0  # bo'linish 0 ga emas
    assert s["avg_slide"] == 0
    assert s["bots_stopped"] == 0
