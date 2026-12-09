"""Moderation settings and reports (modules/moderation/presentation): warn limit, warn mode and
warn time settings; the @admin report flow and the report-admin list (/addreport /delreport
/reportlist); /permapin, which sends a message and pins it; and the @admin tag regex.

Each command is checked for its stored setting or report row and its reply. Non-admin refusals
are checked where the command is guarded.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.moderation.presentation import handlers as mod
from vectorguard.shared.infrastructure.db.models import Group, ReportAdmin

GID = -1005400
ADMIN = 5401
PLAIN = 5402
TARGET = 5403


def _msg(
    text: str,
    uid: int = ADMIN,
    *,
    reply: Any = None,
    chat_type: str = "supergroup",
) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type=chat_type, title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="Reporter"),
        sender_chat=None,
        text=text,
        message_id=500,
        reply_to_message=reply,
        answer=AsyncMock(return_value=SimpleNamespace(message_id=999)),
        reply=AsyncMock(),
    )


def _reply(uid: int = TARGET, message_id: int = 480) -> SimpleNamespace:
    return SimpleNamespace(
        message_id=message_id,
        from_user=SimpleNamespace(id=uid, full_name="Target User"),
        forward_from_chat=None,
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


async def _group(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G", bot_present=True))
    await session.commit()


# ── warn settings ───────────────────────────────────────────────────────────────


async def test_setwarnlimit_clamps_to_one_to_twenty(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/setwarnlimit 99")
    await mod.cmd_setwarnlimit(msg, bot, session)
    group = await session.get(Group, GID)
    assert group.warn_limit == 20
    msg.answer.assert_awaited_once_with(t("mod_warncfg", "en", setting="limit", value="20"))


async def test_setwarnlimit_without_a_number_shows_usage(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/setwarnlimit many")
    await mod.cmd_setwarnlimit(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_warncfg_usage", "en"))


async def test_setwarnmode_accepts_known_actions_only(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    ok = _msg("/setwarnmode kick")
    await mod.cmd_setwarnmode(ok, bot, session)
    assert (await session.get(Group, GID)).warn_action == "kick"
    ok.answer.assert_awaited_once_with(t("mod_warncfg", "en", setting="mode", value="kick"))
    bad = _msg("/setwarnmode explode")
    await mod.cmd_setwarnmode(bad, bot, session)
    assert (await session.get(Group, GID)).warn_action == "kick"
    bad.answer.assert_awaited_once_with(t("mod_warncfg_usage", "en"))


async def test_setwarntime_off_and_durations(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    timed = _msg("/setwarntime 2h")
    await mod.cmd_setwarntime(timed, bot, session)
    assert (await session.get(Group, GID)).warn_time_min == 120
    off = _msg("/setwarntime off")
    await mod.cmd_setwarntime(off, bot, session)
    assert (await session.get(Group, GID)).warn_time_min == 0
    assert off.answer.await_args.args[0] == t("mod_warncfg", "en", setting="time", value="off")


async def test_setwarntime_rejects_a_bad_duration(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/setwarntime soon")
    await mod.cmd_setwarntime(msg, bot, session)
    msg.answer.assert_awaited_once_with(t("mod_warncfg_usage", "en"))


async def test_warn_settings_refused_for_a_non_admin(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/setwarnlimit 5", uid=PLAIN)
    await mod.cmd_setwarnlimit(msg, bot, session)
    assert (await session.get(Group, GID)).warn_limit != 5


# ── @admin report ───────────────────────────────────────────────────────────────


def test_report_tag_matches_admin_mentions_only() -> None:
    from vectorguard.shared.presentation.moderation_helpers import REPORT_TAG_RE

    assert REPORT_TAG_RE.search("hey @admin look")
    from vectorguard.shared.presentation.moderation_helpers import REPORT_TAG_RE

    assert REPORT_TAG_RE.search("@Admins please")
    from vectorguard.shared.presentation.moderation_helpers import REPORT_TAG_RE

    assert REPORT_TAG_RE.search("contact @admin_user") is None
    from vectorguard.shared.presentation.moderation_helpers import REPORT_TAG_RE

    assert REPORT_TAG_RE.search("mail me@admin.com") is None


async def test_report_notifies_listed_admins_as_a_reply(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    session.add(ReportAdmin(group_id=GID, user_id=5501))
    await session.commit()
    replied = _reply(message_id=480)
    replied.reply = AsyncMock()  # the notice is a reply to the reported message
    msg = _msg("/report", uid=PLAIN, reply=replied)
    await mod.cmd_report(msg, bot, session)
    replied.reply.assert_awaited_once()
    body = replied.reply.await_args.args[0]
    assert body.startswith(t("report_alert", "en", reporter="Reporter"))
    assert "tg://user?id=5501" in body


async def test_report_without_listed_admins_does_nothing(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/report", uid=PLAIN)
    await mod.cmd_report(msg, bot, session)
    msg.reply.assert_not_awaited()


async def test_admin_report_is_ignored(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    session.add(ReportAdmin(group_id=GID, user_id=5501))
    await session.commit()
    msg = _msg("/report", uid=ADMIN)
    await mod.cmd_report(msg, bot, session)
    msg.reply.assert_not_awaited()


async def test_addreport_then_delreport_manage_the_list(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    await mod.cmd_addreport(_msg("/addreport", reply=_reply(uid=5601)), bot, session)
    await mod.cmd_addreport(_msg("/addreport", reply=_reply(uid=5601)), bot, session)
    count = await session.scalar(select(func.count()).select_from(ReportAdmin))
    assert count == 1
    await mod.cmd_delreport(_msg("/delreport", reply=_reply(uid=5601)), bot, session)
    assert await session.scalar(select(func.count()).select_from(ReportAdmin)) == 0


async def test_reportlist_shows_listed_admins_or_says_empty(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    empty = _msg("/reportlist")
    await mod.cmd_reportlist(empty, bot, session)
    empty.answer.assert_awaited_once_with(t("reportlist_empty", "en"))
    session.add(ReportAdmin(group_id=GID, user_id=5701))
    await session.commit()
    full = _msg("/reportlist")
    await mod.cmd_reportlist(full, bot, session)
    assert "tg://user?id=5701" in full.answer.await_args.args[0]


async def test_reportlist_is_silent_for_a_non_admin(session: AsyncSession, bot: AsyncMock) -> None:
    await _group(session)
    msg = _msg("/reportlist", uid=PLAIN)
    await mod.cmd_reportlist(msg, bot, session)
    msg.answer.assert_not_awaited()


# ── /permapin ───────────────────────────────────────────────────────────────────


async def test_permapin_sends_and_pins_the_text_silently(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    pin = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "pin_message", pin)
    msg = _msg("/permapin <b>rules</b>")
    await mod.cmd_permapin(msg, bot, session)
    msg.answer.assert_awaited_once_with("<b>rules</b>")
    pin.assert_awaited_once_with(bot.id, GID, 999, notify=False)


async def test_permapin_escapes_text_when_the_html_send_fails(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    pin = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "pin_message", pin)
    msg = _msg("/permapin <b>rules")
    sent = SimpleNamespace(message_id=1000)
    msg.answer = AsyncMock(side_effect=[RuntimeError("bad html"), sent])
    await mod.cmd_permapin(msg, bot, session)
    assert msg.answer.await_args_list[1].args[0] == "&lt;b&gt;rules"
    pin.assert_awaited_once_with(bot.id, GID, 1000, notify=False)
