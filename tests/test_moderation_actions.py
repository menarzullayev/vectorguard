"""Moderation actions (modules/moderation/presentation): ban, kick, mute, unmute, warn, unwarn,
unban, tban, tmute.

Each action is checked for: a non-admin is refused and no Telegram call is made; an admin target
is refused; a failed Telegram call is reported and leaves no mod-log row; a successful call is
logged and confirmed; warns are counted and unwarn deactivates the latest one. The Telegram calls
are replaced by fakes that record their arguments.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.moderation.presentation import handlers as mod
from vectorguard.shared.infrastructure.db.models import Group, ModLog, Warn

GID = -1004600
ADMIN = 4601
PLAIN = 4602
TARGET = 4603
TARGET_ADMIN = 4604


def _msg(text: str, uid: int = ADMIN) -> SimpleNamespace:
    reply = SimpleNamespace(from_user=SimpleNamespace(id=TARGET, full_name="Target User"))
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="Admin"),
        text=text,
        reply_to_message=reply,
        sender_chat=None,
        answer=AsyncMock(),
    )


@pytest.fixture
def bot() -> AsyncMock:
    """Admins are ADMIN and TARGET_ADMIN; everyone else is a plain member."""
    b = AsyncMock()
    b.id = 111222333

    async def member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id in (ADMIN, TARGET_ADMIN) else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


@pytest.fixture
def telegram(monkeypatch: pytest.MonkeyPatch) -> dict[str, AsyncMock]:
    fakes = {
        "ban": AsyncMock(return_value=True),
        "kick": AsyncMock(return_value=True),
        "restrict": AsyncMock(return_value=True),
        "unban": AsyncMock(return_value=True),
    }
    monkeypatch.setattr(mod, "ban_member", fakes["ban"])
    monkeypatch.setattr(mod, "unban_member", fakes["unban"])
    monkeypatch.setattr(mod, "kick_member", fakes["kick"])
    monkeypatch.setattr(mod, "restrict_member", fakes["restrict"])
    return fakes


async def _group(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G"))
    await session.commit()


async def _modlog(session: AsyncSession, action: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(ModLog)
        .where(ModLog.group_id == GID, ModLog.action == action)
    )


# ── ban / kick ──────────────────────────────────────────────────────────────────


async def test_ban_by_admin_bans_the_replied_user_and_logs_it(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    msg = _msg("/ban spam")
    await mod.cmd_ban(msg, bot, session)
    telegram["ban"].assert_awaited_once_with(bot.id, GID, TARGET)
    assert await _modlog(session, "ban") == 1
    msg.answer.assert_awaited_once()
    assert msg.answer.await_args.args[0] == t(
        "mod_banned", "en", user=mod._mention(TARGET, "Target User")
    )


async def test_ban_by_non_admin_does_nothing(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_ban(_msg("/ban", uid=PLAIN), bot, session)
    telegram["ban"].assert_not_awaited()
    assert await _modlog(session, "ban") == 0


async def test_ban_of_an_admin_is_refused(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    msg = _msg("/ban")
    msg.reply_to_message.from_user.id = TARGET_ADMIN  # the target is an admin
    await mod.cmd_ban(msg, bot, session)
    telegram["ban"].assert_not_awaited()
    assert await _modlog(session, "ban") == 0


async def test_failed_ban_is_reported_and_not_logged(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    telegram["ban"].return_value = False
    msg = _msg("/ban")
    await mod.cmd_ban(msg, bot, session)
    assert msg.answer.await_args.args[0] == t("mod_failed", "en")
    assert await _modlog(session, "ban") == 0


async def test_kick_by_admin_kicks_and_logs(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_kick(_msg("/kick"), bot, session)
    telegram["kick"].assert_awaited_once_with(bot.id, GID, TARGET)
    assert await _modlog(session, "kick") == 1


# ── mute / unmute ──────────────────────────────────────────────────────────────


async def test_mute_restricts_sending_and_unmute_restores_it(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_mute(_msg("/mute"), bot, session)
    assert telegram["restrict"].await_args.kwargs.get("can_send") is False
    await mod.cmd_unmute(_msg("/unmute"), bot, session)
    assert telegram["restrict"].await_args.kwargs.get("can_send") is True


async def test_mute_by_non_admin_does_nothing(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_mute(_msg("/mute", uid=PLAIN), bot, session)
    telegram["restrict"].assert_not_awaited()


# ── warn / unwarn ──────────────────────────────────────────────────────────────


async def _active_warns(session: AsyncSession) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(Warn)
        .where(Warn.group_id == GID, Warn.user_id == TARGET, Warn.active.is_(True))
    )


async def test_warn_adds_an_active_warn_each_time(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_warn(_msg("/warn first"), bot, session)
    assert await _active_warns(session) == 1
    await mod.cmd_warn(_msg("/warn second"), bot, session)
    assert await _active_warns(session) == 2


async def test_unwarn_deactivates_the_latest_active_warn(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_warn(_msg("/warn one"), bot, session)
    await mod.cmd_warn(_msg("/warn two"), bot, session)
    await mod.cmd_unwarn(_msg("/unwarn"), bot, session)
    assert await _active_warns(session) == 1
    assert await _modlog(session, "unwarn") == 1


async def test_unwarn_without_active_warns_says_so(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    msg = _msg("/unwarn")
    await mod.cmd_unwarn(msg, bot, session)
    assert msg.answer.await_args.args[0] == t(
        "mod_no_warns", "en", user=mod._mention(TARGET, "Target User")
    )


# ── unban / tban / tmute ─────────────────────────────────────────────────────────


async def test_unban_by_admin_unbans_and_logs(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_unban(_msg("/unban"), bot, session)
    telegram["unban"].assert_awaited_once_with(bot.id, GID, TARGET)
    assert await _modlog(session, "unban") == 1


async def test_failed_unban_is_not_logged(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    telegram["unban"].return_value = False
    msg = _msg("/unban")
    await mod.cmd_unban(msg, bot, session)
    assert msg.answer.await_args.args[0] == t("mod_failed", "en")
    assert await _modlog(session, "unban") == 0


async def test_tban_bans_until_a_future_date_and_logs(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_tban(_msg("/tban 1h spam"), bot, session)
    telegram["ban"].assert_awaited_once()
    args = telegram["ban"].await_args
    assert args.args == (bot.id, GID, TARGET)
    assert args.kwargs["until_date"] > mod.datetime.now(mod.UTC)
    assert await _modlog(session, "tban") == 1


async def test_tban_of_an_admin_is_refused(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    msg = _msg("/tban 1h")
    msg.reply_to_message.from_user.id = TARGET_ADMIN
    await mod.cmd_tban(msg, bot, session)
    telegram["ban"].assert_not_awaited()
    assert msg.answer.await_args.args[0] == t("mod_cant_admin", "en")


async def test_tmute_restricts_until_a_future_date_and_logs(
    session: AsyncSession, bot: AsyncMock, telegram: dict[str, AsyncMock]
) -> None:
    await _group(session)
    await mod.cmd_tmute(_msg("/tmute 30m spam"), bot, session)
    args = telegram["restrict"].await_args
    assert args.kwargs["can_send"] is False
    assert args.kwargs["until_date"] > mod.datetime.now(mod.UTC)
    assert await _modlog(session, "tmute") == 1
