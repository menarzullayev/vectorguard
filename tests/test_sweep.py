"""Timeout sweep: eskirgan pending → kick; approved bo'lsa kick qilmaslik."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.verification.infrastructure.verification import (
    store_join_request,
    upsert_group,
)
from vectorguard.modules.verification.presentation.sweep import timeout_sweep
from vectorguard.shared.infrastructure.db.models import JoinRequest

GID = -1009999999999


async def _old_pending(session: AsyncSession, nonce: str, user_id: int, minutes_ago: int = 10):
    await upsert_group(session, chat_id=GID, title="T")
    req = await store_join_request(
        session,
        group_id=GID,
        bot_id=TEST_BOT_ID,
        user_id=user_id,
        username=None,
        full_name="U",
        query_id="q",
        nonce=nonce,
    )
    await session.flush()
    # created_at ni o'tmishga suramiz (server_default hozirni qo'yadi)
    old = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    await session.execute(
        update(JoinRequest).where(JoinRequest.id == req.id).values(created_at=old)
    )
    return req


async def test_sweep_kicks_expired_pending(session: AsyncSession, mock_bot: AsyncMock):
    await _old_pending(session, nonce="k1", user_id=101)
    await session.commit()

    kicked = await timeout_sweep(session)

    assert kicked == 1
    mock_bot.ban_chat_member.assert_awaited()  # kick = ban + unban
    mock_bot.unban_chat_member.assert_awaited()


async def test_sweep_marks_timeout_status(session: AsyncSession, mock_bot: AsyncMock):
    req = await _old_pending(session, nonce="k2", user_id=102)
    await session.commit()
    await timeout_sweep(session)
    await session.refresh(req)
    assert req.status == "timeout"


async def test_sweep_skips_recent_pending(session: AsyncSession, mock_bot: AsyncMock):
    # 1 daqiqa oldingi — cutoff (5 daqiqa) ichida, tegilmaydi
    await _old_pending(session, nonce="fresh", user_id=103, minutes_ago=1)
    await session.commit()
    kicked = await timeout_sweep(session)
    assert kicked == 0
    mock_bot.ban_chat_member.assert_not_awaited()


async def test_sweep_skips_user_with_approved(session: AsyncSession, mock_bot: AsyncMock):
    """Edge case: foydalanuvchi shu guruhda approved bo'lsa — kick QILINMAYDI."""
    await upsert_group(session, chat_id=GID, title="T")
    # Eski pending (kick nomzodi)
    await _old_pending(session, nonce="p1", user_id=200)
    # Xuddi shu foydalanuvchining approved so'rovi
    approved = await store_join_request(
        session,
        group_id=GID,
        bot_id=TEST_BOT_ID,
        user_id=200,
        username=None,
        full_name="U",
        query_id="q2",
        nonce="a1",
    )
    approved.status = "approved"
    await session.commit()

    kicked = await timeout_sweep(session)

    assert kicked == 0  # approved bor → kick yo'q
    mock_bot.ban_chat_member.assert_not_awaited()
