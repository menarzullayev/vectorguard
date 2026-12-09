"""Admin modul (Rose-parity): /admincache /adminerror /anonadmin + promote/demote polish.

Qamrov: _guard anon-admin & admin_error mantiqi, kesh invalidatsiya, toggle'lar, promote
maxsus lavozim, demote self/owner/non-admin himoyalari, _parse_onoff.
"""

import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.moderation.presentation.handlers import (
    cmd_admincache,
    cmd_adminerror,
    cmd_anonadmin,
    cmd_demote,
    cmd_promote,
)
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.presentation.moderation_helpers import _guard, _parse_onoff

GID = -1002500


def _grp(text: str, uid: int = 1, sender_chat=None):
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        reply_to_message=None,
        sender_chat=sender_chat,
        answer=AsyncMock(),
    )


# ── _parse_onoff ────────────────────────────────────────────────────────────────
def test_parse_onoff():
    assert _parse_onoff("/x on") is True
    assert _parse_onoff("/x yes") is True
    assert _parse_onoff("/x off") is False
    assert _parse_onoff("/x no") is False
    assert _parse_onoff("/x") is None  # argument yo'q → toggle
    assert _parse_onoff("/x maybe") is None  # noaniq → toggle


# ── /admincache ─────────────────────────────────────────────────────────────────
async def test_admincache_invalidates(session: AsyncSession, mock_bot):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache[GID] = ({1, 2, 3}, time.monotonic() + 999)
    await cmd_admincache(_grp("/admincache"), mock_bot, session)
    assert GID not in admin_cache._cache  # kesh tozalandi


# ── /adminerror + /anonadmin toggle ─────────────────────────────────────────────
async def test_adminerror_explicit_and_toggle(session: AsyncSession, mock_bot):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    await cmd_adminerror(_grp("/adminerror off"), mock_bot, session)
    assert (await session.get(Group, GID)).admin_error is False  # explicit off
    await cmd_adminerror(_grp("/adminerror on"), mock_bot, session)
    assert (await session.get(Group, GID)).admin_error is True  # explicit on
    await cmd_adminerror(_grp("/adminerror"), mock_bot, session)
    assert (await session.get(Group, GID)).admin_error is False  # arg yo'q → toggle


async def test_anonadmin_toggle(session: AsyncSession, mock_bot):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    await cmd_anonadmin(_grp("/anonadmin on"), mock_bot, session)
    assert (await session.get(Group, GID)).anon_admin is True


# ── _guard: anonim admin ────────────────────────────────────────────────────────
async def test_guard_anon_blocked_by_default(session: AsyncSession, mock_bot):
    session.add(Group(id=GID, title="G"))  # anon_admin default False
    await session.commit()
    msg = _grp("/ban 5", sender_chat=SimpleNamespace(id=GID))
    assert await _guard(msg, mock_bot, session) is None
    msg.answer.assert_awaited()  # anon_blocked xabari (admin_error default on)


async def test_guard_anon_allowed_when_on(session: AsyncSession, mock_bot):
    session.add(Group(id=GID, title="G", anon_admin=True))
    await session.commit()
    msg = _grp("/ban 5", sender_chat=SimpleNamespace(id=GID))
    res = await _guard(msg, mock_bot, session)
    assert res is not None and res[1] == GID  # actor_id = guruh (anonim)


async def test_guard_other_channel_not_anon_admin(session: AsyncSession, mock_bot):
    # boshqa kanal nomidan yozish (sender_chat.id != chat.id) → anonim admin EMAS
    session.add(Group(id=GID, title="G", anon_admin=True))
    await session.commit()
    msg = _grp("/ban 5", sender_chat=SimpleNamespace(id=-999))
    assert await _guard(msg, mock_bot, session) is None


# ── _guard: admin_error jim rejim ───────────────────────────────────────────────
async def test_guard_admin_error_silent(session: AsyncSession, mock_bot):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="member"))
    session.add(Group(id=GID, title="G", admin_error=False))
    await session.commit()
    msg = _grp("/ban 5")
    assert await _guard(msg, mock_bot, session) is None
    msg.answer.assert_not_awaited()  # jim — xato xabari yo'q


async def test_guard_admin_error_on_replies(session: AsyncSession, mock_bot):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="member"))
    msg = _grp("/ban 5")  # guruh yo'q → admin_error default True
    assert await _guard(msg, mock_bot, session) is None
    msg.answer.assert_awaited()


# ── promote polish ──────────────────────────────────────────────────────────────
def _member_by_id(admins: set[int]):
    async def gcm(chat_id, user_id):
        return SimpleNamespace(status="administrator" if user_id in admins else "member")

    return AsyncMock(side_effect=gcm)


async def test_promote_with_custom_title(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = _member_by_id({1})  # actor admin, target 999 emas
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    mock_bot.set_chat_administrator_custom_title = AsyncMock(return_value=True)
    await cmd_promote(_grp("/promote 999 Moderator"), mock_bot, session)
    mock_bot.set_chat_administrator_custom_title.assert_awaited_once()
    assert mock_bot.set_chat_administrator_custom_title.await_args.args[2] == "Moderator"


async def test_promote_title_failure_reported(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = _member_by_id({1})
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    mock_bot.set_chat_administrator_custom_title = AsyncMock(side_effect=Exception("no perm"))
    msg = _grp("/promote 999 Moderator")
    await cmd_promote(msg, mock_bot, session)
    mock_bot.promote_chat_member.assert_awaited_once()  # baribir ko'tarildi
    reply = msg.answer.await_args.args[0]
    assert "Moderator" not in reply  # lavozim o'rnatilmadi → nomi ko'rsatilmaydi


async def test_promote_already_admin_blocked(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    await cmd_promote(_grp("/promote 999"), mock_bot, session)
    mock_bot.promote_chat_member.assert_not_awaited()  # allaqachon admin → ko'tarilmaydi


async def test_promote_title_truncated_to_16(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = _member_by_id({1})
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    mock_bot.set_chat_administrator_custom_title = AsyncMock(return_value=True)
    await cmd_promote(_grp("/promote 999 ThisTitleIsWayTooLong"), mock_bot, session)
    assert len(mock_bot.set_chat_administrator_custom_title.await_args.args[2]) == 16


# ── demote polish ───────────────────────────────────────────────────────────────
async def test_demote_self_blocked(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    await cmd_demote(_grp("/demote 1", uid=1), mock_bot, session)  # o'zini
    mock_bot.promote_chat_member.assert_not_awaited()


async def test_demote_owner_blocked(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID

    async def gcm(chat_id, user_id):
        return SimpleNamespace(status="creator" if user_id == 999 else "administrator")

    mock_bot.get_chat_member = AsyncMock(side_effect=gcm)
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    await cmd_demote(_grp("/demote 999"), mock_bot, session)
    mock_bot.promote_chat_member.assert_not_awaited()  # egani demote qilib bo'lmaydi


async def test_demote_non_admin(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = _member_by_id({1})  # target 999 admin emas
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    await cmd_demote(_grp("/demote 999"), mock_bot, session)
    mock_bot.promote_chat_member.assert_not_awaited()


async def test_demote_admin_succeeds(session: AsyncSession, mock_bot):
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.promote_chat_member = AsyncMock(return_value=True)
    await cmd_demote(_grp("/demote 999"), mock_bot, session)
    mock_bot.promote_chat_member.assert_awaited_once()  # admin → demote bo'ldi
