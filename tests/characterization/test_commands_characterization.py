"""Characterization of the commands handler (modules/commands/presentation): replies and state.

Written before PR2c moves the module. Expected texts are the t() keys the handlers render for
lang "en"; the fallbacks and keyboards are pinned as they are produced now. A change here means
the user-visible reply changed: update the expectation only with a reason.
"""

import html
import urllib.parse
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.commands.presentation import handlers as commands
from vectorguard.shared.infrastructure.db.models import Group

GID = -1002700


def _chat(chat_type: str = "supergroup", admin: bool = True) -> SimpleNamespace:
    status = "administrator" if admin else "member"
    return SimpleNamespace(
        id=GID,
        type=chat_type,
        title="Test Group",
        get_member=AsyncMock(return_value=SimpleNamespace(status=status)),
    )


def _msg(
    text: str | None = None,
    *,
    chat_type: str = "supergroup",
    uid: int = 42,
    admin: bool = True,
    bot: Any = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        chat=_chat(chat_type, admin),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="U"),
        text=text,
        message_id=10,
        message_thread_id=None,
        ephemeral_message_id=None,
        reply_to_message=None,
        bot=bot,
        answer=AsyncMock(),
        reply=AsyncMock(),
    )


def _query(data: str, message: Any = None) -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=42, language_code="en"),
        message=message,
        answer=AsyncMock(),
    )


def _bot_mock(username: str = "vg_bot") -> AsyncMock:
    bot = AsyncMock()
    bot.me = AsyncMock(return_value=SimpleNamespace(username=username))
    return bot


async def _add_group(session: AsyncSession, **kw: Any) -> Group:
    g = Group(id=GID, title="Test Group", **kw)
    session.add(g)
    await session.commit()
    return g


# ── /start ──────────────────────────────────────────────────────────────────────
async def test_start_private_sends_welcome_with_start_keyboard(session: AsyncSession) -> None:
    bot = _bot_mock("vg_bot")
    msg = _msg(chat_type="private")
    await commands.cmd_start(msg, bot, session)
    msg.answer.assert_awaited_once()
    args, kwargs = msg.answer.await_args
    assert args == (t("start", "en"),)
    assert isinstance(kwargs["reply_markup"], InlineKeyboardMarkup)


async def test_start_group_with_ref_records_source_and_stays_silent(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _add_group(session)
    record = AsyncMock()
    monkeypatch.setattr(commands.growth_db, "record_source", record)
    msg = _msg(chat_type="supergroup", uid=7)
    cmd = SimpleNamespace(args="ref_abc")
    await commands.cmd_start(msg, _bot_mock(), session, cmd)
    record.assert_awaited_once()
    assert record.await_args.args[1].id == GID
    assert record.await_args.args[2] == "ref_abc"
    assert record.await_args.args[3] == 7
    msg.answer.assert_not_awaited()


async def test_start_group_with_ref_but_unknown_group_does_nothing(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = AsyncMock()
    monkeypatch.setattr(commands.growth_db, "record_source", record)
    msg = _msg(chat_type="supergroup")
    await commands.cmd_start(msg, _bot_mock(), session, SimpleNamespace(args="ref_x"))
    record.assert_not_awaited()
    msg.answer.assert_not_awaited()


# ── callbacks: guide / language / help / premium / clone ─────────────────────────
async def test_guide_sends_photo_when_asset_exists(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert commands.GUIDE_PHOTO.is_file()
    message = MagicMock(spec=Message)
    message.answer_photo = AsyncMock()
    message.answer = AsyncMock()
    q = _query("guide", message)
    await commands.cb_guide(q, session)
    message.answer_photo.assert_awaited_once()
    assert message.answer_photo.await_args.kwargs["caption"] == t("guide", "en")
    message.answer.assert_not_awaited()
    q.answer.assert_awaited_once()


async def test_guide_falls_back_to_text_without_asset(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    monkeypatch.setattr(commands, "GUIDE_PHOTO", tmp_path / "missing.png")
    message = MagicMock(spec=Message)
    message.answer_photo = AsyncMock()
    message.answer = AsyncMock()
    await commands.cb_guide(_query("guide", message), session)
    message.answer.assert_awaited_once_with(t("guide", "en"))
    message.answer_photo.assert_not_awaited()


async def test_guide_inaccessible_message_only_acks(session: AsyncSession) -> None:
    q = _query("guide", message=None)
    await commands.cb_guide(q, session)
    q.answer.assert_awaited_once()


async def test_user_lang_persists_and_edits_start_message(session: AsyncSession) -> None:
    from vectorguard.shared.infrastructure.user_lang import resolve_lang

    message = MagicMock(spec=Message)
    message.edit_text = AsyncMock()
    q = _query("ul:uz", message)
    await commands.cb_user_lang(q, _bot_mock("vg_bot"), session)
    assert await resolve_lang(session, q.from_user) == "uz"
    message.edit_text.assert_awaited_once()
    assert message.edit_text.await_args.args[0] == t("start", "uz")
    q.answer.assert_awaited_once()


async def test_help_command_sends_rich_message(session: AsyncSession) -> None:
    bot = _bot_mock()
    bot.send_rich_message = AsyncMock()
    msg = _msg("/help", chat_type="private", bot=bot)
    await commands.cmd_help(msg, bot, session)
    bot.send_rich_message.assert_awaited_once()
    assert bot.send_rich_message.await_args.kwargs["chat_id"] == msg.chat.id
    msg.answer.assert_not_awaited()


async def test_help_falls_back_to_plain_when_rich_rejected(session: AsyncSession) -> None:
    from vectorguard.shared.presentation import help_content as hc

    bot = _bot_mock()
    bot.send_rich_message = AsyncMock(side_effect=TelegramAPIError(method=MagicMock(), message="x"))
    msg = _msg("/help", chat_type="private", bot=bot)
    await commands.cmd_help(msg, bot, session)
    msg.answer.assert_awaited_once()
    assert msg.answer.await_args.args[0] == hc.help_plain("en")


async def test_help_category_uses_category_key(session: AsyncSession) -> None:
    from vectorguard.shared.presentation import help_content as hc

    bot = _bot_mock()
    bot.send_rich_message = AsyncMock()
    message = MagicMock(spec=Message)
    message.chat = SimpleNamespace(id=GID)
    q = _query("help:cat:filters", message)
    await commands.cb_help_category(q, bot, session)
    kw = bot.send_rich_message.await_args.kwargs
    assert kw["rich_message"].html == hc.category_detail_html("en", "filters")
    assert kw["reply_markup"] == hc.category_back_kb("en")
    q.answer.assert_awaited_once()


async def test_help_category_without_message_only_acks(session: AsyncSession) -> None:
    bot = _bot_mock()
    q = _query("help:cat:filters", message=None)
    await commands.cb_help_category(q, bot, session)
    q.answer.assert_awaited_once()
    bot.send_rich_message.assert_not_called()


async def test_start_premium_and_clone_info_texts(session: AsyncSession) -> None:
    from vectorguard.shared.application.tiers import STAR_PRICES

    message = MagicMock(spec=Message)
    message.answer = AsyncMock()
    await commands.cb_start_premium(_query("start:premium", message), session)
    assert message.answer.await_args.args[0] == t(
        "start_premium_info", "en", core=STAR_PRICES["core"], premium=STAR_PRICES["premium"]
    )
    message.answer.reset_mock()
    await commands.cb_start_clone(_query("start:clone", message), session)
    message.answer.assert_awaited_once_with(t("start_clone_info", "en"))


# ── /stats, /mau, /referral ─────────────────────────────────────────────────────
async def test_stats_in_private_is_refused(session: AsyncSession) -> None:
    msg = _msg("/stats", chat_type="private")
    await commands.cmd_stats(msg, session)
    msg.answer.assert_awaited_once_with(t("only_group", "en"))


async def test_stats_in_group_replies_without_bot_as_fallback(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/stats", bot=None)
    await commands.cmd_stats(msg, session)
    msg.answer.assert_awaited_once()
    assert t("stats_title", "en", title="Test Group") in msg.answer.await_args.args[0]


async def test_mau_ignored_for_non_root(session: AsyncSession) -> None:
    msg = _msg("/mau", chat_type="private", uid=999999)
    await commands.cmd_mau(msg, _bot_mock(), session)
    msg.answer.assert_not_awaited()
    msg.reply.assert_not_awaited()


async def test_mau_ignored_in_group_even_for_root(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "root_admins_raw", "5005")
    msg = _msg("/mau", chat_type="supergroup", uid=5005)
    await commands.cmd_mau(msg, _bot_mock(), session)
    msg.answer.assert_not_awaited()


async def test_mau_for_root_in_private_renders_summary(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "root_admins_raw", "5005")
    msg = _msg("/mau", chat_type="private", uid=5005, bot=None)
    await commands.cmd_mau(msg, _bot_mock(), session)
    msg.answer.assert_awaited_once()
    text = msg.answer.await_args.args[0]
    assert "DAU 0" in text and "MAU 0" in text and "total 0" in text


async def test_referral_for_private_user_builds_share_keyboard(session: AsyncSession) -> None:
    from vectorguard.shared.domain import growth as growth_rules

    bot = _bot_mock("vg_bot")
    msg = _msg("/referral", chat_type="private", uid=77, bot=bot)
    await commands.cmd_referral(msg, bot, session)
    msg.answer.assert_awaited_once()
    kb = msg.answer.await_args.kwargs["reply_markup"]
    url = kb.inline_keyboard[0][0].url
    link = growth_rules.add_to_group_url("vg_bot", growth_rules.referral_ref(77))
    assert url.startswith("https://t.me/share/url?url=")
    assert urllib.parse.quote(link, safe="") in url


async def test_referral_ignored_in_group(session: AsyncSession) -> None:
    bot = _bot_mock()
    msg = _msg("/referral", chat_type="supergroup")
    await commands.cmd_referral(msg, bot, session)
    msg.answer.assert_not_awaited()


# ── /branding ───────────────────────────────────────────────────────────────────
async def test_branding_non_admin_gets_private_refusal(session: AsyncSession) -> None:
    await _add_group(session)
    bot = _bot_mock()
    bot.send_message = AsyncMock()
    msg = _msg("/branding", admin=False, bot=bot)
    await commands.cmd_branding(msg, session, SimpleNamespace(args=None))
    bot.send_message.assert_awaited_once()
    assert bot.send_message.await_args.args[1] == t("only_admin", "en")
    msg.answer.assert_not_awaited()


async def test_branding_admin_unknown_group_refused(session: AsyncSession) -> None:
    bot = _bot_mock()
    bot.send_message = AsyncMock()
    msg = _msg("/branding", bot=bot)
    await commands.cmd_branding(msg, session, SimpleNamespace(args=None))
    assert bot.send_message.await_args.args[1] == t("group_not_found", "en")


async def test_branding_off_is_premium_only_for_free_group(session: AsyncSession) -> None:
    from vectorguard.shared.application.tiers import effective_tier

    g = await _add_group(session)
    assert effective_tier(g) != "premium"
    bot = _bot_mock()
    bot.send_message = AsyncMock()
    msg = _msg("/branding off", bot=bot)
    await commands.cmd_branding(msg, session, SimpleNamespace(args="off"))
    assert bot.send_message.await_args.args[1] == t("branding_premium_only", "en")
    await session.refresh(g)
    assert g.show_branding is not False


async def test_branding_on_state_reported(session: AsyncSession) -> None:
    from vectorguard.shared.application import growth as growth_app

    g = await _add_group(session)
    bot = _bot_mock()
    bot.send_message = AsyncMock()
    msg = _msg("/branding on", bot=bot)
    await commands.cmd_branding(msg, session, SimpleNamespace(args="on"))
    await session.refresh(g)
    assert g.show_branding is True
    expected_state = "ON" if growth_app.branding_enabled(g) else "OFF"
    assert bot.send_message.await_args.args[1] == t("branding_state", "en", state=expected_state)


# ── /health ─────────────────────────────────────────────────────────────────────
async def test_health_non_admin_refused(session: AsyncSession) -> None:
    bot = _bot_mock()
    bot.send_message = AsyncMock()
    msg = _msg("/health", admin=False, bot=bot)
    await commands.cmd_health(msg, bot, session)
    assert bot.send_message.await_args.args[1] == t("only_admin", "en")


async def test_health_admin_gets_rendered_checks(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vectorguard.modules.setup_health.application import setup_health

    monkeypatch.setattr(commands, "check_group", AsyncMock(return_value=["c"]))
    render = MagicMock(return_value="HEALTH-TEXT")
    monkeypatch.setattr(setup_health, "render", render)
    bot = _bot_mock("vg_bot")
    bot.send_message = AsyncMock()
    msg = _msg("/health", bot=bot)
    await commands.cmd_health(msg, bot, session)
    render.assert_called_once()
    assert render.call_args.args[0] == ["c"]
    assert render.call_args.args[1] == "en"
    assert render.call_args.args[2] == "Test Group"
    assert bot.send_message.await_args.args[1] == "HEALTH-TEXT"


# ── /setwelcome, /rules, /setrules ──────────────────────────────────────────────
async def test_setwelcome_saves_text_and_clears_media(session: AsyncSession) -> None:
    g = await _add_group(session, welcome_media_id="fid", welcome_media_type="photo")
    msg = _msg("/setwelcome Hello <b>you</b>")
    await commands.cmd_setwelcome(msg, session)
    await session.refresh(g)
    assert g.welcome_message == "Hello <b>you</b>"
    assert g.welcome_media_id is None and g.welcome_media_type is None
    msg.answer.assert_awaited_once_with(
        t("welcome_saved", "en", text=html.escape("Hello <b>you</b>"))
    )


async def test_setwelcome_without_text_shows_usage(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/setwelcome")
    await commands.cmd_setwelcome(msg, session)
    msg.answer.assert_awaited_once_with(t("setwelcome_usage", "en"))


async def test_setwelcome_non_admin_refused(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/setwelcome hi", admin=False)
    await commands.cmd_setwelcome(msg, session)
    msg.answer.assert_awaited_once_with(t("only_admin", "en"))


async def test_rules_not_set_then_set(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/rules")
    await commands.cmd_rules(msg, session)
    msg.answer.assert_awaited_once_with(t("rules_not_set", "en"))

    msg2 = _msg("/setrules No spam & be kind")
    await commands.cmd_setrules(msg2, session)
    msg2.answer.assert_awaited_once_with(t("rules_saved", "en"))

    msg3 = _msg("/rules")
    await commands.cmd_rules(msg3, session)
    msg3.answer.assert_awaited_once_with(
        t("rules_show", "en", rules=html.escape("No spam & be kind"))
    )


async def test_setrules_usage_and_non_admin(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/setrules")
    await commands.cmd_setrules(msg, session)
    msg.answer.assert_awaited_once_with(t("setrules_usage", "en"))

    msg2 = _msg("/setrules x", admin=False)
    await commands.cmd_setrules(msg2, session)
    msg2.answer.assert_awaited_once_with(t("only_admin", "en"))


async def test_rules_and_setwelcome_in_private_refused(session: AsyncSession) -> None:
    for handler, text in (
        (commands.cmd_rules, "/rules"),
        (commands.cmd_setrules, "/setrules a"),
        (commands.cmd_setwelcome, "/setwelcome a"),
    ):
        msg = _msg(text, chat_type="private")
        await handler(msg, session)
        msg.answer.assert_awaited_once_with(t("only_group", "en"))


async def test_setwelcome_clips_to_the_column_length(session: AsyncSession) -> None:
    # PostgreSQL/MySQL reject longer text (db-matrix); the stored value must fit the column (1000)
    await _add_group(session)
    msg = _msg("/setwelcome " + "w" * 1500)
    await commands.cmd_setwelcome(msg, session)
    assert (await session.get(Group, GID)).welcome_message == "w" * 1000


async def test_setrules_clips_to_the_column_length(session: AsyncSession) -> None:
    await _add_group(session)
    msg = _msg("/setrules " + "r" * 2500)
    await commands.cmd_setrules(msg, session)
    assert (await session.get(Group, GID)).rules_text == "r" * 2000
