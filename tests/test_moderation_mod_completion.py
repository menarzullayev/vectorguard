"""Moderation completion commands (modules/moderation/presentation): /del, /purge, /modlog, the d/s
prefix variants (/dban /sban /dmute /smute /dkick /skick /dwarn /swarn), /promote, /demote,
/adminlist, /admincache, /adminerror, /anonadmin, pins, range purge (/spurge /purgefrom /purgeto),
and warn management (/warns /rmwarn /resetwarn).

Each command is checked for its Telegram calls, its stored result, and its reply. The
non-admin refusal is checked where the command is guarded. Telegram calls and the private reply
helpers are replaced by fakes.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.moderation.presentation import handlers as mod
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, ModLog, Warn

GID = -1005300
ADMIN = 5301
PLAIN = 5302
TARGET = 5303


def _msg(
    text: str,
    uid: int = ADMIN,
    *,
    reply: Any = None,
    message_id: int = 500,
    chat_type: str = "supergroup",
) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type=chat_type, title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="Admin"),
        sender_chat=None,
        text=text,
        message_id=message_id,
        reply_to_message=reply,
        answer=AsyncMock(return_value=SimpleNamespace(message_id=999)),
    )


def _reply(uid: int = TARGET, message_id: int = 480, name: str = "Target User") -> SimpleNamespace:
    return SimpleNamespace(
        message_id=message_id,
        from_user=SimpleNamespace(id=uid, full_name=name),
        forward_from_chat=None,
    )


def _statuses(admin_uid: int, extra: dict[int, str]) -> Any:
    """get_chat_member fake: ADMIN is an administrator; `extra` sets other users' status."""

    async def lookup(chat_id: int, user_id: int) -> SimpleNamespace:
        if user_id == admin_uid:
            return SimpleNamespace(status="administrator")
        return SimpleNamespace(status=extra.get(user_id, "member"))

    return lookup


@pytest.fixture
def bot() -> AsyncMock:
    b = AsyncMock()
    b.id = 111222333

    async def member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


@pytest.fixture
def private_reply(monkeypatch: pytest.MonkeyPatch) -> dict[str, AsyncMock]:
    fakes = {"private": AsyncMock(), "rich": AsyncMock()}
    monkeypatch.setattr(mod, "reply_private", fakes["private"])
    monkeypatch.setattr(mod, "reply_rich", fakes["rich"])
    return fakes


async def _group(session: AsyncSession, **flags: Any) -> None:
    session.add(Group(id=GID, title="G", bot_present=True, **flags))
    await session.commit()


async def _modlog(session: AsyncSession, action: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(ModLog)
        .where(ModLog.group_id == GID, ModLog.action == action)
    )


async def _active_warns(session: AsyncSession, uid: int = TARGET) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(Warn)
        .where(Warn.group_id == GID, Warn.user_id == uid, Warn.active.is_(True))
    )


# ── /del and /purge ─────────────────────────────────────────────────────────────


async def test_del_removes_the_replied_and_command_messages_and_logs(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    await mod.cmd_del(_msg("/del", reply=_reply(message_id=480), message_id=500), bot, session)
    assert [c.args for c in bot.delete_message.await_args_list] == [(GID, 480), (GID, 500)]
    assert await _modlog(session, "del") == 1


async def test_del_without_reply_asks_for_one(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/del")
    await mod.cmd_del(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_reply_needed", "en"))
    bot.delete_message.assert_not_awaited()


async def test_purge_deletes_the_range_in_chunks_and_reports_the_count(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/purge", reply=_reply(message_id=490), message_id=500)
    await mod.cmd_purge(msg, bot, session)
    bot.delete_messages.assert_awaited_once_with(GID, list(range(490, 501)))
    msg.answer.assert_awaited_once_with(t("mod_purged", "en", n=11))
    assert await _modlog(session, "purge") == 1


async def test_purge_refuses_a_range_above_the_limit(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(mod.settings, "purge_max", 5)
    msg = _msg("/purge", reply=_reply(message_id=100), message_id=500)
    await mod.cmd_purge(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_purge_too_big", "en", n=5))
    bot.delete_messages.assert_not_awaited()


# ── /modlog ─────────────────────────────────────────────────────────────────────


async def test_modlog_empty_is_sent_privately(
    session: AsyncSession, bot: AsyncMock, private_reply: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_modlog(_msg("/modlog"), bot, session)
    private_reply["private"].assert_awaited_once()
    assert private_reply["private"].await_args.args[1] == t("mod_log_empty", "en")


async def test_modlog_lists_recent_actions_in_a_rich_reply(
    session: AsyncSession, bot: AsyncMock, private_reply: dict[str, AsyncMock]
) -> None:
    await _group(session)
    session.add(ModLog(group_id=GID, actor_id=ADMIN, target_id=TARGET, action="ban", reason="spam"))
    await session.commit()
    await mod.cmd_modlog(_msg("/modlog"), bot, session)
    private_reply["rich"].assert_awaited_once()
    plain = private_reply["rich"].await_args.args[2]
    assert t("mod_log_title", "en") in plain
    assert "<b>ban</b>" in plain and str(TARGET) in plain and "(spam)" in plain


# ── d/s prefix variants ─────────────────────────────────────────────────────────


async def test_dban_deletes_the_replied_message_bans_and_says_so(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    ban = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "ban_member", ban)
    msg = _msg("/dban", reply=_reply(message_id=480), message_id=500)
    await mod.cmd_dban(msg, bot, session)
    ban.assert_awaited_once_with(bot.id, GID, TARGET)
    bot.delete_message.assert_awaited_once_with(GID, 480)
    assert await _modlog(session, "ban") == 1
    msg.answer.assert_awaited_once_with(
        t("mod_banned", "en", user=mod._mention(TARGET, "Target User"))
    )


async def test_sban_is_silent_and_deletes_the_command_too(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(mod, "ban_member", AsyncMock(return_value=True))
    msg = _msg("/sban", reply=_reply(message_id=480), message_id=500)
    await mod.cmd_sban(msg, bot, session)
    assert [c.args for c in bot.delete_message.await_args_list] == [(GID, 480), (GID, 500)]
    msg.answer.assert_not_awaited()
    assert await _modlog(session, "ban") == 1


async def test_dmute_failure_reports_it_and_logs_nothing(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(mod, "restrict_member", AsyncMock(return_value=False))
    msg = _msg("/dmute", reply=_reply())
    await mod.cmd_dmute(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_failed", "en"))
    assert await _modlog(session, "mute") == 0


async def test_skick_success_is_logged_silently(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(mod, "kick_member", AsyncMock(return_value=True))
    msg = _msg("/skick", reply=_reply())
    await mod.cmd_skick(msg, bot, session)
    msg.answer.assert_not_awaited()
    assert await _modlog(session, "kick") == 1


async def test_d_variant_refused_for_a_non_admin(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    ban = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "ban_member", ban)
    await mod.cmd_dban(_msg("/dban", uid=PLAIN, reply=_reply()), bot, session)
    ban.assert_not_awaited()


async def test_dwarn_warns_and_removes_the_reply(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session, warn_limit=3)
    await mod.cmd_dwarn(_msg("/dwarn spam", reply=_reply(message_id=480)), bot, session)
    assert await _active_warns(session) == 1
    bot.delete_message.assert_awaited_once_with(GID, 480)


async def test_swarn_warns_quietly(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session, warn_limit=3)
    msg = _msg("/swarn spam", reply=_reply())
    await mod.cmd_swarn(msg, bot, session)
    assert await _active_warns(session) == 1
    msg.answer.assert_not_awaited()


# ── promote / demote / adminlist / admincache ───────────────────────────────────


async def test_promote_gives_admin_rights_with_a_title(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    promote = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "promote_member", promote)
    msg = _msg("/promote Moderator", reply=_reply())
    await mod.cmd_promote(msg, bot, session)
    promote.assert_awaited_once_with(bot.id, GID, TARGET)
    bot.set_chat_administrator_custom_title.assert_awaited_once_with(GID, TARGET, "Moderator")
    assert await _modlog(session, "promote") == 1
    assert msg.answer.await_args.args[0] == t(
        "mod_promoted_titled", "en", user=mod._mention(TARGET, "Target User"), title="Moderator"
    )


async def test_promote_of_an_existing_admin_is_refused(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    promote = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "promote_member", promote)
    bot.get_chat_member = AsyncMock(side_effect=_statuses(ADMIN, {TARGET: "administrator"}))
    msg = _msg("/promote", reply=_reply())
    await mod.cmd_promote(msg, bot, session)
    promote.assert_not_awaited()
    assert msg.answer.await_args.args[0] == t(
        "mod_already_admin", "en", user=mod._mention(TARGET, "Target User")
    )


async def test_demote_refuses_the_owner_and_plain_members(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    demote = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "demote_member", demote)
    bot.get_chat_member = AsyncMock(side_effect=_statuses(ADMIN, {TARGET: "creator"}))
    owner_msg = _msg("/demote", reply=_reply())
    await mod.cmd_demote(owner_msg, bot, session)
    assert owner_msg.answer.await_args.args[0] == t("mod_cant_demote_owner", "en")
    bot.get_chat_member = AsyncMock(side_effect=_statuses(ADMIN, {TARGET: "member"}))
    plain_msg = _msg("/demote", reply=_reply())
    await mod.cmd_demote(plain_msg, bot, session)
    assert plain_msg.answer.await_args.args[0] == t(
        "mod_not_admin", "en", user=mod._mention(TARGET, "Target User")
    )
    demote.assert_not_awaited()


async def test_demote_of_an_admin_is_logged(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    demote = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "demote_member", demote)
    bot.get_chat_member = AsyncMock(side_effect=_statuses(ADMIN, {TARGET: "administrator"}))
    await mod.cmd_demote(_msg("/demote", reply=_reply()), bot, session)
    demote.assert_awaited_once_with(bot.id, GID, TARGET)
    assert await _modlog(session, "demote") == 1


async def test_adminlist_names_admins_and_skips_bots(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    bot.get_chat_administrators = AsyncMock(
        return_value=[
            SimpleNamespace(
                status="creator", user=SimpleNamespace(id=1, is_bot=False, full_name="Owner")
            ),
            SimpleNamespace(
                status="administrator", user=SimpleNamespace(id=2, is_bot=False, full_name="Mod")
            ),
            SimpleNamespace(
                status="administrator", user=SimpleNamespace(id=3, is_bot=True, full_name="Bot")
            ),
        ]
    )
    msg = _msg("/adminlist")
    await mod.cmd_adminlist(msg, bot, session)
    body = msg.answer.await_args.args[0]
    assert "👑" in body and "Owner" in body and "Mod" in body and "Bot" not in body


async def test_adminlist_reports_a_failed_lookup(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    bot.get_chat_administrators = AsyncMock(side_effect=RuntimeError("down"))
    msg = _msg("/adminlist")
    await mod.cmd_adminlist(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_failed", "en"))


async def test_admincache_clears_the_cached_admin_set(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    admin_cache._cache[GID] = ({ADMIN}, float("inf"))
    msg = _msg("/admincache")
    await mod.cmd_admincache(msg, bot, session)
    assert GID not in admin_cache._cache
    msg.answer.assert_awaited_once_with(t("admincache_done", "en"))


# ── adminerror / anonadmin toggles ──────────────────────────────────────────────


async def test_adminerror_off_turns_the_error_reply_off(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, admin_error=True)
    group = await session.get(Group, GID)
    msg = _msg("/adminerror off")
    await mod.cmd_adminerror(msg, bot, session)
    assert group.admin_error is False
    msg.answer.assert_awaited_once_with(t("adminerror_off", "en"))


async def test_anonadmin_on_lets_anonymous_admins_use_commands(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, anon_admin=False)
    group = await session.get(Group, GID)
    msg = _msg("/anonadmin on")
    await mod.cmd_anonadmin(msg, bot, session)
    assert group.anon_admin is True
    msg.answer.assert_awaited_once_with(t("anonadmin_on", "en"))


# ── pins ────────────────────────────────────────────────────────────────────────


async def test_pin_replied_message_with_loud_notice(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    pin = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "pin_message", pin)
    await mod.cmd_pin(_msg("/pin loud", reply=_reply(message_id=480)), bot, session)
    pin.assert_awaited_once_with(bot.id, GID, 480, notify=True)


async def test_pin_without_reply_asks_for_one(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/pin")
    await mod.cmd_pin(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_reply_needed", "en"))


async def test_unpin_and_unpinall_report_failure(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(mod, "unpin_message", AsyncMock(return_value=False))
    monkeypatch.setattr(mod, "unpin_all", AsyncMock(return_value=True))
    msg = _msg("/unpin", reply=_reply(message_id=480))
    await mod.cmd_unpin(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_failed", "en"))
    all_msg = _msg("/unpinall")
    await mod.cmd_unpinall(all_msg, bot, session)
    all_msg.answer.assert_awaited_once_with(t("mod_unpinall", "en"))


# ── range purge ─────────────────────────────────────────────────────────────────


async def test_purgefrom_then_purgeto_deletes_the_range(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    await mod.cmd_purgefrom(_msg("/purgefrom", reply=_reply(message_id=470)), bot, session)
    await mod.cmd_purgeto(_msg("/purgeto", reply=_reply(message_id=473)), bot, session)
    bot.delete_messages.assert_awaited_once_with(GID, [470, 471, 472, 473])
    assert await _modlog(session, "purge") == 1


async def test_purgeto_without_a_start_mark_is_refused(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/purgeto", reply=_reply())
    await mod.cmd_purgeto(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_purge_from_needed", "en"))
    bot.delete_messages.assert_not_awaited()


async def test_spurge_deletes_the_range_silently(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/spurge", reply=_reply(message_id=497), message_id=500)
    await mod.cmd_spurge(msg, bot, session)
    bot.delete_messages.assert_awaited_once_with(GID, [497, 498, 499, 500])
    msg.answer.assert_not_awaited()


# ── warn management ─────────────────────────────────────────────────────────────


async def test_rmwarn_deactivates_the_latest_active_warn(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, warn_limit=5)
    session.add_all(
        [
            Warn(group_id=GID, user_id=TARGET, admin_id=ADMIN, reason="a"),
            Warn(group_id=GID, user_id=TARGET, admin_id=ADMIN, reason="b"),
        ]
    )
    await session.commit()
    msg = _msg("/rmwarn", reply=_reply())
    await mod.cmd_rmwarn(msg, bot, session)
    assert await _active_warns(session) == 1
    assert await _modlog(session, "unwarn") == 1


async def test_resetwarn_clears_every_active_warn(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session, warn_limit=5)
    session.add_all(
        [Warn(group_id=GID, user_id=TARGET, admin_id=ADMIN, reason=r) for r in ("a", "b", "c")]
    )
    await session.commit()
    msg = _msg("/resetwarn", reply=_reply())
    await mod.cmd_resetwarn(msg, bot, session)
    assert await _active_warns(session) == 0
    msg.answer.assert_awaited_once_with(
        t("mod_warns_reset", "en", user=mod._mention(TARGET, "Target User"))
    )


async def test_warns_lists_active_reasons_privately(
    session: AsyncSession, bot: AsyncMock, private_reply: dict[str, AsyncMock]
) -> None:
    await _group(session, warn_limit=5)
    session.add(Warn(group_id=GID, user_id=TARGET, admin_id=ADMIN, reason="flooding"))
    await session.commit()
    await mod.cmd_warns(_msg("/warns", uid=PLAIN, reply=_reply()), bot, session)
    body = private_reply["private"].await_args.args[1]
    assert "flooding" in body and "5" in body
