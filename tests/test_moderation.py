"""Moderatsiya: parse_duration, target resolve, warn count, ban/unban."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.moderation.presentation.handlers import cmd_delreaction, cmd_purgereactions
from vectorguard.shared.infrastructure.db.models import Warn
from vectorguard.shared.infrastructure.member_actions import ban_member, unban_member
from vectorguard.shared.infrastructure.moderation_helpers import _active_warns, _mention, _resolve
from vectorguard.shared.presentation.moderation_helpers import _fmt_dur, parse_duration

GID = -1002000


# ── Sof funksiyalar ───────────────────────────────────────────────────────────


def test_parse_duration():
    assert parse_duration("30m").total_seconds() == 1800
    assert parse_duration("2h").total_seconds() == 7200
    assert parse_duration("1d").total_seconds() == 86400
    assert parse_duration("bad") is None
    assert parse_duration("10x") is None
    assert parse_duration("") is None


def test_fmt_dur():
    assert _fmt_dur(timedelta(hours=2)) == "2h"
    assert _fmt_dur(timedelta(days=1)) == "1d"
    assert _fmt_dur(timedelta(minutes=30)) == "30m"


def test_mention_escapes():
    m = _mention(5, "<b>evil</b>")
    assert "&lt;b&gt;evil" in m and "<b>evil</b>" not in m
    assert "tg://user?id=5" in m


# ── Ban / Unban (mock bot) ────────────────────────────────────────────────────


async def test_ban_member(mock_bot: AsyncMock):
    assert await ban_member(TEST_BOT_ID, GID, 555) is True
    mock_bot.ban_chat_member.assert_awaited_once()


async def test_tban_passes_until_date(mock_bot: AsyncMock):
    until = datetime.now(UTC) + timedelta(hours=2)
    await ban_member(TEST_BOT_ID, GID, 555, until_date=until)
    assert mock_bot.ban_chat_member.await_args.kwargs["until_date"] == until


async def test_unban_only_if_banned(mock_bot: AsyncMock):
    assert await unban_member(TEST_BOT_ID, GID, 555) is True
    assert mock_bot.unban_chat_member.await_args.kwargs.get("only_if_banned") is True


# ── Warn hisobi ───────────────────────────────────────────────────────────────


async def test_active_warns_counts_only_active(session: AsyncSession):
    for _ in range(3):
        session.add(Warn(group_id=GID, user_id=5, admin_id=1, reason=None, active=True))
    session.add(Warn(group_id=GID, user_id=5, admin_id=1, reason="old", active=False))
    session.add(Warn(group_id=GID, user_id=9, admin_id=1, reason=None, active=True))  # boshqa user
    await session.commit()
    assert await _active_warns(session, GID, 5) == 3  # faqat faol, faqat shu user
    assert await _active_warns(session, GID, 999) == 0


# ── Target resolve ────────────────────────────────────────────────────────────


def _msg(text: str, reply_uid: int | None = None) -> Message:
    d = datetime.now(UTC)
    chat = Chat(id=GID, type="supergroup")
    admin = TgUser(id=1, is_bot=False, first_name="Admin")
    reply = None
    if reply_uid is not None:
        reply = Message.model_construct(
            message_id=1,
            date=d,
            chat=chat,
            from_user=TgUser(id=reply_uid, is_bot=False, first_name="Target"),
        )
    return Message.model_construct(
        message_id=2, date=d, chat=chat, from_user=admin, reply_to_message=reply, text=text
    )


async def test_resolve_from_reply(mock_bot: AsyncMock):
    r = await _resolve(_msg("/ban spam reason", reply_uid=999), mock_bot)
    assert r is not None
    uid, _name, reason = r
    assert uid == 999 and reason == "spam reason"


async def test_resolve_from_id_arg(mock_bot: AsyncMock):
    r = await _resolve(_msg("/ban 12345 flooding"), mock_bot)
    assert r is not None
    uid, _name, reason = r
    assert uid == 12345 and reason == "flooding"


async def test_resolve_no_target(mock_bot: AsyncMock):
    # reply yo'q, argument yo'q → None
    assert await _resolve(_msg("/ban"), mock_bot) is None


# ── Reaksiya moderatsiyasi (Bot API 10.0) ─────────────────────────────────────


def _grp(text, reply_uid=None, reply_msg_id=50):
    reply = None
    if reply_uid is not None:
        reply = SimpleNamespace(
            from_user=SimpleNamespace(id=reply_uid, full_name="Spammer"),
            message_id=reply_msg_id,
        )
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        text=text,
        reply_to_message=reply,
        answer=AsyncMock(),
    )


async def test_purgereactions_calls_delete_all(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.delete_all_message_reactions = AsyncMock(return_value=True)
    await cmd_purgereactions(_grp("/purgereactions", reply_uid=999), mock_bot, session)
    mock_bot.delete_all_message_reactions.assert_awaited_once()
    assert mock_bot.delete_all_message_reactions.await_args.kwargs["user_id"] == 999


async def test_delreaction_targets_message_and_user(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.delete_message_reaction = AsyncMock(return_value=True)
    await cmd_delreaction(_grp("/delreaction", reply_uid=999, reply_msg_id=77), mock_bot, session)
    kw = mock_bot.delete_message_reaction.await_args.kwargs
    assert kw["message_id"] == 77 and kw["user_id"] == 999


async def test_delreaction_needs_reply(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.delete_message_reaction = AsyncMock()
    await cmd_delreaction(_grp("/delreaction", reply_uid=None), mock_bot, session)
    mock_bot.delete_message_reaction.assert_not_awaited()  # reply yo'q → o'chirmaydi


async def test_purgereactions_non_admin_blocked(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="member"))
    mock_bot.delete_all_message_reactions = AsyncMock()
    await cmd_purgereactions(_grp("/purgereactions", reply_uid=999), mock_bot, session)
    mock_bot.delete_all_message_reactions.assert_not_awaited()  # admin emas


# ── Log kanal (Faza 2) ────────────────────────────────────────────────────────


async def test_setlog_stores_channel(session: AsyncSession, mock_bot: AsyncMock):
    from vectorguard.modules.moderation.presentation.handlers import cmd_setlog
    from vectorguard.shared.infrastructure.db.models import Group

    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.send_message = AsyncMock()
    session.add(Group(id=GID, title="G"))
    await session.commit()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        text="/setlog -1009999",
        reply_to_message=None,
        answer=AsyncMock(),
    )
    await cmd_setlog(msg, mock_bot, session)
    mock_bot.send_message.assert_awaited()  # kanalga test xabar
    g = await session.get(Group, GID)
    assert g.log_chat_id == -1009999 and g.log_bot_id == TEST_BOT_ID


async def test_log_mirrors_to_channel(session: AsyncSession, mock_bot: AsyncMock, monkeypatch):
    from vectorguard.modules.moderation.presentation import handlers as moderation
    from vectorguard.shared.infrastructure.core import registry
    from vectorguard.shared.infrastructure.db.models import Group

    monkeypatch.setattr(registry, "get_bot", lambda _bid: mock_bot)
    mock_bot.send_message = AsyncMock()
    session.add(Group(id=GID, title="G", log_chat_id=-100777, log_bot_id=TEST_BOT_ID))
    await session.commit()
    await moderation._log(session, GID, 1, 222, "ban", "spam")
    mock_bot.send_message.assert_awaited_once()  # log kanalga mirror
    assert mock_bot.send_message.await_args.args[0] == -100777


async def test_log_no_mirror_when_off(session: AsyncSession, mock_bot: AsyncMock, monkeypatch):
    from vectorguard.modules.moderation.presentation import handlers as moderation
    from vectorguard.shared.infrastructure.core import registry
    from vectorguard.shared.infrastructure.db.models import Group

    monkeypatch.setattr(registry, "get_bot", lambda _bid: mock_bot)
    mock_bot.send_message = AsyncMock()
    session.add(Group(id=GID, title="G"))  # log_chat_id yo'q
    await session.commit()
    await moderation._log(session, GID, 1, 222, "ban", None)
    mock_bot.send_message.assert_not_awaited()


# ── Clean Commands (Faza 3) ───────────────────────────────────────────────────


async def test_cleancommands_toggle(session: AsyncSession, mock_bot: AsyncMock):
    from vectorguard.modules.moderation.presentation.handlers import cmd_cleancommands
    from vectorguard.shared.infrastructure.db.models import Group

    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    session.add(Group(id=GID, title="G"))
    await session.commit()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        text="/cleancommands",
        answer=AsyncMock(),
    )
    await cmd_cleancommands(msg, mock_bot, session)
    assert (await session.get(Group, GID)).clean_commands is True  # yoqildi
    await cmd_cleancommands(msg, mock_bot, session)
    assert (await session.get(Group, GID)).clean_commands is False  # o'chirildi


async def test_clean_command_middleware(session: AsyncSession, mock_bot: AsyncMock):
    from vectorguard.shared.infrastructure.db.models import Group
    from vectorguard.shared.presentation.cleancmd import CleanCommandMiddleware, clean_cmd_cache

    mw = CleanCommandMiddleware()

    async def handler(event, data):
        return "ok"

    ev = Message.model_construct(
        message_id=77,
        chat=Chat.model_construct(id=GID, type="supergroup"),
        text="/ban",
        caption=None,
    )
    # ON → buyruq xabari o'chiriladi
    session.add(Group(id=GID, title="G", clean_commands=True))
    await session.commit()
    clean_cmd_cache.invalidate(GID)
    mock_bot.delete_message = AsyncMock()
    await mw(handler, ev, {"session": session, "bot": mock_bot})
    mock_bot.delete_message.assert_awaited_once()
    # OFF → o'chirilmaydi
    g = await session.get(Group, GID)
    g.clean_commands = False
    await session.commit()
    clean_cmd_cache.invalidate(GID)
    mock_bot.delete_message.reset_mock()
    await mw(handler, ev, {"session": session, "bot": mock_bot})
    mock_bot.delete_message.assert_not_awaited()
