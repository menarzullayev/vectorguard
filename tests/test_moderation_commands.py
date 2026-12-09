"""Moderation command paths not covered elsewhere (modules/moderation/presentation).

Covered here: the guard for anonymous admins and non-admins, target resolution (reply, id,
username, bad input), the reaction commands (/delreaction, /purgereactions), the log channel
commands (/setlog, /unsetlog, /logchannel) with the mirror to the log channel, /cleancommands,
timed targets for /tban, and the warn escalation at the warn limit.

Each command is checked for its Telegram calls, its stored result and its reply text.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.moderation.presentation import handlers as mod
from vectorguard.shared.infrastructure import member_actions
from vectorguard.shared.infrastructure.db.models import Group, ModLog, Warn

GID = -1005100
ADMIN = 5101
PLAIN = 5102
TARGET = 5103


def _msg(
    text: str,
    uid: int = ADMIN,
    *,
    reply: Any = None,
    sender_chat: Any = None,
    chat_type: str = "supergroup",
) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type=chat_type, title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="Admin"),
        sender_chat=sender_chat,
        text=text,
        reply_to_message=reply,
        answer=AsyncMock(),
    )


def _reply(uid: int = TARGET, name: str = "Target User", **extra: Any) -> SimpleNamespace:
    return SimpleNamespace(
        message_id=900,
        from_user=SimpleNamespace(id=uid, full_name=name),
        **extra,
    )


@pytest.fixture
def bot() -> AsyncMock:
    b = AsyncMock()
    b.id = 111222333

    async def member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


async def _group(session: AsyncSession, **flags: Any) -> Group:
    group = Group(id=GID, title="G", bot_present=True, **flags)
    session.add(group)
    await session.commit()
    return group


async def _modlog(session: AsyncSession, action: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(ModLog)
        .where(ModLog.group_id == GID, ModLog.action == action)
    )


# ── guard ───────────────────────────────────────────────────────────────────────


async def test_anonymous_admin_is_allowed_when_group_allows_it(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, anon_admin=True)
    anon = SimpleNamespace(id=GID, title="G")
    result = await mod._guard(_msg("/unwarn", sender_chat=anon), bot, session)
    assert result == ("en", GID)


async def test_anonymous_admin_is_refused_with_message_when_admin_error_is_on(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, anon_admin=False, admin_error=True)
    anon = SimpleNamespace(id=GID, title="G")
    msg = _msg("/unwarn", sender_chat=anon)
    assert await mod._guard(msg, bot, session) is None
    msg.answer.assert_awaited_once_with(t("anon_blocked", "en"))


async def test_non_admin_is_refused_silently_when_admin_error_is_off(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, admin_error=False)
    msg = _msg("/kick", uid=PLAIN)
    assert await mod._guard(msg, bot, session) is None
    msg.answer.assert_not_awaited()


async def test_command_in_private_chat_is_refused(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/ban", chat_type="private")
    assert await mod._guard(msg, bot, session) is None
    msg.answer.assert_awaited_once_with(t("only_group", "en"))


# ── target resolution ───────────────────────────────────────────────────────────


async def test_resolve_takes_the_reply_author_and_the_rest_as_reason(
    bot: AsyncMock,
) -> None:
    msg = _msg("/unwarn spamming links", reply=_reply())
    assert await mod._resolve(msg, bot) == (TARGET, "Target User", "spamming links")


async def test_resolve_accepts_a_numeric_id_argument(bot: AsyncMock) -> None:
    assert await mod._resolve(_msg("/unwarn 7777 reason"), bot) == (7777, "7777", "reason")


async def test_resolve_looks_up_a_username_argument(bot: AsyncMock) -> None:
    bot.get_chat = AsyncMock(return_value=SimpleNamespace(id=8888, full_name="Named User"))
    assert await mod._resolve(_msg("/unwarn @named"), bot) == (8888, "Named User", None)


async def test_resolve_gives_none_when_username_is_unknown(bot: AsyncMock) -> None:
    bot.get_chat = AsyncMock(side_effect=TelegramAPIError(method=None, message="not found"))
    assert await mod._resolve(_msg("/unwarn @nobody"), bot) is None


async def test_resolve_timed_reply_takes_duration_and_reason(bot: AsyncMock) -> None:
    msg = _msg("/tban 2h spam", reply=_reply())
    uid, name, dur, reason = await mod._resolve_timed(msg, bot)
    assert (uid, name, reason) == (TARGET, "Target User", "spam")
    assert dur.total_seconds() == 2 * 3600


async def test_resolve_timed_argument_form_takes_user_duration_and_reason(bot: AsyncMock) -> None:
    uid, name, dur, reason = await mod._resolve_timed(_msg("/tban 7777 30m bots"), bot)
    assert (uid, name, reason) == (7777, "7777", "bots")
    assert dur.total_seconds() == 30 * 60


async def test_resolve_timed_rejects_an_unknown_duration(bot: AsyncMock) -> None:
    assert await mod._resolve_timed(_msg("/tban 7777 forever"), bot) is None


# ── reaction moderation ─────────────────────────────────────────────────────────


async def test_delreaction_removes_the_replied_users_reaction(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    bot.delete_message_reaction = AsyncMock()
    await mod.cmd_delreaction(_msg("/delreaction", reply=_reply()), bot, session)
    bot.delete_message_reaction.assert_awaited_once_with(
        chat_id=GID, message_id=900, user_id=TARGET
    )
    assert await _modlog(session, "delreaction") == 1


async def test_delreaction_without_reply_asks_for_one(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    bot.delete_message_reaction = AsyncMock()
    msg = _msg("/delreaction")
    await mod.cmd_delreaction(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_reply_needed", "en"))
    bot.delete_message_reaction.assert_not_awaited()


async def test_delreaction_telegram_error_is_reported_and_not_logged(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    bot.delete_message_reaction = AsyncMock(
        side_effect=TelegramAPIError(method=None, message="boom")
    )
    msg = _msg("/delreaction", reply=_reply())
    await mod.cmd_delreaction(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_failed", "en"))
    assert await _modlog(session, "delreaction") == 0


async def test_purgereactions_clears_all_reactions_of_the_target(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    bot.delete_all_message_reactions = AsyncMock()
    await mod.cmd_purgereactions(_msg("/purgereactions", reply=_reply()), bot, session)
    bot.delete_all_message_reactions.assert_awaited_once_with(chat_id=GID, user_id=TARGET)
    assert await _modlog(session, "purgereactions") == 1


async def test_purgereactions_for_an_unknown_target_says_so(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    bot.delete_all_message_reactions = AsyncMock()
    msg = _msg("/purgereactions")
    await mod.cmd_purgereactions(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_no_target", "en"))
    bot.delete_all_message_reactions.assert_not_awaited()


# ── log channel ─────────────────────────────────────────────────────────────────


async def test_setlog_from_a_forwarded_reply_connects_the_channel(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    channel = SimpleNamespace(id=-100777)
    msg = _msg("/setlog", reply=_reply(forward_from_chat=channel))
    await mod.cmd_setlog(msg, bot, session)
    bot.send_message.assert_awaited_once_with(-100777, t("setlog_connected", "en"))
    group = await session.get(Group, GID)
    assert (group.log_chat_id, group.log_bot_id) == (-100777, bot.id)
    msg.answer.assert_awaited_once_with(t("setlog_done", "en"))


async def test_setlog_without_a_channel_shows_usage(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/setlog")
    await mod.cmd_setlog(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("setlog_usage", "en"))


async def test_setlog_fails_when_the_bot_cannot_post_to_the_channel(
    session: AsyncSession, bot: AsyncMock
) -> None:
    group = await _group(session)
    bot.send_message = AsyncMock(side_effect=TelegramAPIError(method=None, message="no rights"))
    msg = _msg("/setlog -100777")
    await mod.cmd_setlog(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("setlog_failed", "en"))
    assert group.log_chat_id is None


async def test_unsetlog_clears_the_channel_and_logchannel_reports_it(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, log_chat_id=-100777, log_bot_id=bot.id)
    await mod.cmd_logchannel(_msg("/logchannel"), bot, session)
    msg = _msg("/unsetlog")
    await mod.cmd_unsetlog(msg, bot, session)
    group = await session.get(Group, GID)
    assert group.log_chat_id is None and group.log_bot_id is None
    msg.answer.assert_awaited_once_with(t("unsetlog_done", "en"))
    off = _msg("/logchannel")
    await mod.cmd_logchannel(off, bot, session)
    off.answer.assert_awaited_once_with(t("logchannel_off", "en"))


async def test_actions_are_mirrored_to_the_log_channel(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vectorguard.shared.infrastructure.core import registry

    await _group(session, log_chat_id=-100777, log_bot_id=424242)
    log_bot = AsyncMock()
    monkeypatch.setattr(registry, "get_bot", lambda bot_id: log_bot if bot_id == 424242 else None)
    await mod._log(session, GID, ADMIN, TARGET, "warn", "spam")
    log_bot.send_message.assert_awaited_once()
    chat_id, text = log_bot.send_message.await_args.args
    assert chat_id == -100777
    assert "warn" in text and str(TARGET) in text and "spam" in text


# ── /cleancommands ──────────────────────────────────────────────────────────────


async def test_cleancommands_toggles_the_group_setting(
    session: AsyncSession, bot: AsyncMock
) -> None:
    group = await _group(session, clean_commands=False)
    msg = _msg("/cleancommands")
    await mod.cmd_cleancommands(msg, bot, session)
    assert group.clean_commands is True
    msg.answer.assert_awaited_with(t("cleancommands_on", "en"))
    await mod.cmd_cleancommands(_msg("/cleancommands"), bot, session)
    assert group.clean_commands is False


# ── warn escalation ─────────────────────────────────────────────────────────────


async def test_reaching_the_warn_limit_applies_the_action_and_resets_warns(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        member_actions, "get_bot", lambda bot_id: bot
    )  # restrict_member's bot lookup
    await _group(session, warn_limit=2, warn_action="mute", warn_time_min=0)
    bot.restrict_chat_member = AsyncMock(return_value=True)
    bot.send_message = AsyncMock()
    await mod.cmd_warn(_msg("/warn 5103 first", reply=_reply()), bot, session)
    bot.restrict_chat_member.assert_not_awaited()
    await mod.cmd_warn(_msg("/warn 5103 second", reply=_reply()), bot, session)
    bot.restrict_chat_member.assert_awaited_once()
    assert bot.restrict_chat_member.await_args.kwargs["permissions"].can_send_messages is False
    assert await _modlog(session, "autowarn") == 1
    active = await session.scalar(
        select(func.count()).select_from(Warn).where(Warn.group_id == GID, Warn.active.is_(True))
    )
    assert active == 0
    bot.send_message.assert_awaited_once()
