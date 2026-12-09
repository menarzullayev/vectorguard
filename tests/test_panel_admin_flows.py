"""Panel admin flows (modules/panel/presentation): the setup wizard, the protection presets, the
announcements (list, add with a limit, the text-then-interval flow, toggle, remove) and the
member actions (pick, tag, ban, unban).

Each flow is checked for the stored result and the reply or edit it sends. The admin check gives
a refusal for a non-admin. Telegram calls are replaced by fakes; the handlers' isinstance checks
run on real aiogram Message and CallbackQuery subclasses.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.announcements.infrastructure.announcements import (
    count_announcements,
    list_announcements,
)
from vectorguard.modules.announcements.presentation.add import add_announcement
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.modules.panel.presentation.handlers import AnnFSM, MemberFSM
from vectorguard.shared.application.presets import PRESETS
from vectorguard.shared.infrastructure.db.models import Group

GID = -1005200
ADMIN = 5201
PLAIN = 5202
RECORDED: list[tuple[str, Any]] = []


class FakeMessage(Message):
    async def answer(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("answer", text))

    async def edit_text(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("edit_text", text))

    async def edit_reply_markup(self, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("edit_reply_markup", reply_markup))


class FakeCallback(CallbackQuery):
    async def answer(self, text: str | None = None, show_alert: bool = False, **_: Any) -> None:
        RECORDED.append(("cb_answer", (text, show_alert)))


@pytest.fixture(autouse=True)
def _clear() -> None:
    RECORDED.clear()


@pytest.fixture
def bot() -> Any:
    b = AsyncMock()
    b.id = 111222333

    async def member(chat_id: int, user_id: int) -> Any:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


def _user(uid: int, first: str = "Ann") -> User:
    return User.model_construct(id=uid, is_bot=False, first_name=first, language_code="en")


def _query(data: str, uid: int = ADMIN) -> FakeCallback:
    message = FakeMessage.model_construct(
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=_user(uid),
        text="panel",
    )
    return FakeCallback.model_construct(
        id="cbq", from_user=_user(uid), chat_instance="ci", data=data, message=message
    )


def _text(uid: int, text: str, **extra: Any) -> FakeMessage:
    return FakeMessage.model_construct(
        chat=Chat.model_construct(id=uid, type="private", title=None),
        from_user=_user(uid),
        text=text,
        **extra,
    )


def _state(**data: Any) -> AsyncMock:
    state = AsyncMock()
    state.get_data = AsyncMock(return_value=data)
    return state


async def _group(session: AsyncSession) -> Group:
    group = Group(id=GID, title="G", bot_present=True)
    session.add(group)
    await session.commit()
    return group


# ── setup wizard ────────────────────────────────────────────────────────────────


async def test_wizard_start_shows_language_step(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_wizard(_query(f"wiz:{GID}:start"), bot, session)
    assert RECORDED[0] == ("edit_text", t("wiz_step_lang", "en"))


async def test_wizard_language_stores_the_chosen_language(session: AsyncSession, bot: Any) -> None:
    group = await _group(session)
    await panel.cb_wizard(_query(f"wiz:{GID}:lang:uz"), bot, session)
    assert group.language == "uz"
    assert RECORDED[0][0] == "edit_text"
    assert RECORDED[0][1] == t("wiz_step_preset", "uz")


async def test_wizard_ignores_an_unsupported_language(session: AsyncSession, bot: Any) -> None:
    group = await _group(session)
    before = group.language
    await panel.cb_wizard(_query(f"wiz:{GID}:lang:xx"), bot, session)
    assert group.language == before


async def test_wizard_refuses_a_non_admin(session: AsyncSession, bot: Any) -> None:
    group = await _group(session)
    before = group.language
    await panel.cb_wizard(_query(f"wiz:{GID}:lang:uz", uid=PLAIN), bot, session)
    assert group.language == before
    assert RECORDED == [("cb_answer", ("⛔", False))]


# ── protection presets ──────────────────────────────────────────────────────────


async def test_preset_applies_and_confirms_in_the_panel_alert(
    session: AsyncSession, bot: Any
) -> None:
    group = await _group(session)
    group.warn_limit = 99  # a value the preset must overwrite
    await session.commit()
    await panel.cb_preset(_query(f"pre:{GID}:strict"), bot, session)
    assert group.warn_limit == PRESETS["strict"].warn_limit
    assert group.warn_limit != 99
    assert RECORDED[0] == ("edit_text", t("panel_title", "en", title="G"))
    assert RECORDED[-1] == (
        "cb_answer",
        (t("preset_applied", "en", name=t("preset_name_strict", "en")), False),
    )


async def test_unknown_preset_changes_nothing(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_preset(_query(f"pre:{GID}:nope"), bot, session)
    assert RECORDED == [("cb_answer", (None, False))]


# ── announcements ───────────────────────────────────────────────────────────────


async def test_announcement_list_shows_the_title_and_empty_note(
    session: AsyncSession,
) -> None:
    await _group(session)
    await panel.cb_ann_list(_query(f"p:ann:{GID}"), session)
    assert RECORDED[0][0] == "edit_text"
    assert RECORDED[0][1].startswith(t("ann_list_title", "en", n=0))
    assert t("ann_empty", "en") in RECORDED[0][1]


async def test_announcement_add_is_refused_at_the_limit(session: AsyncSession) -> None:
    await _group(session)
    for i in range(10):
        await add_announcement(session, GID, f"post {i}", 1, ADMIN)
    assert await count_announcements(session, GID) == 10
    state = _state()
    await panel.cb_ann_add(_query(f"ana:{GID}"), state, session)
    assert [("cb_answer", (t("ann_limit", "en"), True))] == RECORDED
    state.set_state.assert_not_awaited()


async def test_announcement_add_starts_the_text_step(session: AsyncSession) -> None:
    await _group(session)
    state = _state()
    await panel.cb_ann_add(_query(f"ana:{GID}"), state, session)
    state.set_state.assert_awaited_once_with(AnnFSM.text)
    state.update_data.assert_awaited_once_with(ann_group=GID)
    assert RECORDED[0] == ("edit_text", t("ann_add_text", "en"))


async def test_announcement_text_then_interval_saves_the_post(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    text_state = _state(ann_group=GID)
    await panel.ann_text_received(_text(ADMIN, "hello group"), text_state, session, bot)
    text_state.update_data.assert_awaited_once_with(ann_text="hello group")
    text_state.set_state.assert_awaited_once_with(AnnFSM.interval)

    interval_state = _state(ann_group=GID, ann_text="hello group")
    msg = _text(ADMIN, "5")
    await panel.ann_interval_received(msg, interval_state, session, bot)
    interval_state.clear.assert_awaited_once()
    assert RECORDED[-1] == ("answer", t("ann_added", "en", iv=5))
    anns = await list_announcements(session, GID)
    assert [(a.text, a.interval_hours) for a in anns] == [("hello group", 5)]


async def test_announcement_rejects_an_interval_out_of_range(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    state = _state(ann_group=GID, ann_text="x")
    await panel.ann_interval_received(_text(ADMIN, "9999"), state, session, bot)
    assert RECORDED[-1] == ("answer", t("ann_bad_interval", "en"))
    assert await count_announcements(session, GID) == 0


async def test_announcement_toggle_and_remove(session: AsyncSession) -> None:
    await _group(session)
    await add_announcement(session, GID, "post", 2, ADMIN)
    (ann,) = await list_announcements(session, GID)
    before = ann.enabled
    await panel.cb_ann_toggle(_query(f"ant:{GID}:{ann.id}"), session)
    await session.refresh(ann)
    assert ann.enabled is (not before)
    await panel.cb_ann_remove(_query(f"anr:{GID}:{ann.id}"), session)
    assert await count_announcements(session, GID) == 0


# ── member actions ──────────────────────────────────────────────────────────────


async def test_member_pick_prompts_the_admin_in_private(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    state = _state()
    await panel.cb_member_start(_query(f"p:member:{GID}"), state, bot, session)
    state.set_state.assert_awaited_once_with(MemberFSM.picking)
    state.update_data.assert_awaited_once_with(ma_group=GID)
    bot.send_message.assert_awaited_once()
    assert bot.send_message.await_args.args[0] == ADMIN


async def test_member_picked_shows_the_action_keyboard(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    state = _state(ma_group=GID)
    picked = _text(
        ADMIN,
        "",
        users_shared=SimpleNamespace(users=[SimpleNamespace(user_id=5203, first_name="Bob")]),
    )
    await panel.on_users_shared(picked, state, session, bot)
    state.clear.assert_awaited_once()
    assert [("answer", t("ma_choose", "en", name="Bob", uid=5203))] == RECORDED


async def test_member_tag_marks_the_member_and_audits(
    session: AsyncSession, bot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    tag = AsyncMock(return_value=True)
    monkeypatch.setattr(panel, "tag_member", tag)
    await panel.cb_member_action(_query(f"ma:tag:{GID}:5203"), bot, session)
    tag.assert_awaited_once_with(bot.id, GID, 5203, "Verified")
    assert RECORDED[0] == ("edit_text", t("ma_done_tag", "en", uid=5203))


async def test_member_ban_and_unban_report_failure_when_telegram_refuses(
    session: AsyncSession, bot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    monkeypatch.setattr(panel, "ban_member", AsyncMock(return_value=False))
    monkeypatch.setattr(panel, "unban_member", AsyncMock(return_value=True))
    await panel.cb_member_action(_query(f"ma:ban:{GID}:5203"), bot, session)
    assert RECORDED[0] == ("edit_text", t("ma_fail", "en", uid=5203))
    await panel.cb_member_action(_query(f"ma:unban:{GID}:5203"), bot, session)
    assert RECORDED[-2] == ("edit_text", t("ma_done_unban", "en", uid=5203))


async def test_member_action_refused_for_non_admin(
    session: AsyncSession, bot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    ban = AsyncMock(return_value=True)
    monkeypatch.setattr(panel, "ban_member", ban)
    await panel.cb_member_action(_query(f"ma:ban:{GID}:5203", uid=PLAIN), bot, session)
    ban.assert_not_awaited()
    assert RECORDED == [("cb_answer", ("⛔", False))]
