"""Panel welcome and verified-tag flows (modules/panel/presentation): the verified tag prompt, save
and clear; the welcome text and media capture (with the stored length limit); and the welcome
preview sent to the admin in private.

Each flow is checked for the stored result, the FSM state and the reply, and the admin refusal
where it applies. Fakes subclass the real aiogram types so the handlers' isinstance checks run.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.modules.panel.presentation.handlers import VTagFSM, WelcomeFSM
from vectorguard.shared.infrastructure.db.models import Group

GID = -1005500
ADMIN = 5501
PLAIN = 5502
RECORDED: list[tuple[str, Any]] = []


class FakeMessage(Message):
    async def answer(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("answer", text))

    async def edit_text(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("edit_text", text))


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


def _user(uid: int) -> User:
    return User.model_construct(
        id=uid, is_bot=False, first_name="Ann", last_name=None, username="ann", language_code="en"
    )


def _query(data: str, uid: int = ADMIN) -> FakeCallback:
    message = FakeMessage.model_construct(
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=_user(uid),
        text="panel",
    )
    return FakeCallback.model_construct(
        id="cbq", from_user=_user(uid), chat_instance="ci", data=data, message=message
    )


def _state(**data: Any) -> AsyncMock:
    state = AsyncMock()
    state.get_data = AsyncMock(return_value=data)
    return state


def _text(text: str, uid: int = ADMIN, **extra: Any) -> FakeMessage:
    return FakeMessage.model_construct(
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=_user(uid),
        text=text,
        **extra,
    )


async def _group(session: AsyncSession, **fields: Any) -> None:
    session.add(Group(id=GID, title="G", bot_present=True, **fields))
    await session.commit()


# ── verified tag ────────────────────────────────────────────────────────────────


async def test_vtag_prompt_shows_none_and_enters_the_tag_step(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    state = _state()
    await panel.cb_vtag(_query(f"p:vtag:{GID}"), state, session)
    state.set_state.assert_awaited_once_with(VTagFSM.waiting)
    assert RECORDED[0] == ("edit_text", t("vtag_prompt", "en", current=t("vtag_none", "en")))


async def test_vtag_text_is_sanitized_and_stored(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    state = _state(group_id=GID)
    await panel.vtag_received(_text("Trusted Seller"), state, session, bot)
    group = await session.get(Group, GID)
    assert group.verified_tag == "Trusted Seller"
    state.clear.assert_awaited_once()
    assert RECORDED[-1] == ("answer", t("vtag_saved", "en", name="Trusted Seller"))


async def test_vtag_empty_after_sanitizing_is_rejected(session: AsyncSession, bot: Any) -> None:
    group = Group(id=GID, title="G", bot_present=True)
    session.add(group)
    await session.commit()
    state = _state(group_id=GID)
    await panel.vtag_received(_text("   "), state, session, bot)
    assert group.verified_tag is None
    assert RECORDED[-1] == ("answer", t("vtag_invalid", "en"))


async def test_vtag_from_a_member_is_not_stored(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    state = _state(group_id=GID)
    await panel.vtag_received(_text("Sneaky", uid=5599), state, session, bot)
    group = await session.get(Group, GID)
    assert group.verified_tag is None
    assert RECORDED == []


async def test_vtag_clear_removes_the_tag(session: AsyncSession, bot: Any) -> None:
    await _group(session, verified_tag="Old")
    state = _state()
    await panel.cb_vtag_clear(_query(f"vtc:{GID}"), state, session)
    group = await session.get(Group, GID)
    assert group.verified_tag is None
    assert RECORDED[0] == ("edit_text", t("vtag_cleared", "en"))


# ── welcome text and media ──────────────────────────────────────────────────────


async def test_welcome_prompt_enters_the_welcome_step(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    state = _state()
    await panel.cb_welcome(_query(f"p:welcome:{GID}"), state, session)
    state.set_state.assert_awaited_once_with(WelcomeFSM.waiting)
    assert RECORDED[0] == ("edit_text", t("welcome_prompt", "en", current=t("welcome_none", "en")))


async def test_welcome_text_replaces_media_and_is_clipped_to_the_column_length(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session, welcome_media_id="old", welcome_media_type="photo")
    group = await session.get(Group, GID)
    long_text = "x" * (panel.WELCOME_MESSAGE_MAX + 50)
    state = _state(group_id=GID)
    await panel.welcome_received(_text(long_text), state, session, bot)
    assert group.welcome_message == "x" * panel.WELCOME_MESSAGE_MAX
    assert group.welcome_media_id is None and group.welcome_media_type is None


async def test_welcome_media_stores_the_largest_photo_and_its_caption(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    group = await session.get(Group, GID)
    photo = _text(
        None,
        photo=[SimpleNamespace(file_id="small"), SimpleNamespace(file_id="large")],
        video=None,
        animation=None,
        caption="hello {first}",
    )
    state = _state(group_id=GID)
    await panel.welcome_media_received(photo, state, session, bot)
    assert (group.welcome_media_id, group.welcome_media_type) == ("large", "photo")
    assert group.welcome_message == "hello {first}"
    assert RECORDED[-1] == ("answer", t("welcome_media_saved", "en"))


async def test_welcome_media_video_and_animation_are_kinds_of_their_own(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    group = await session.get(Group, GID)
    video = _text(
        None, photo=None, video=SimpleNamespace(file_id="v1"), animation=None, caption=None
    )
    await panel.welcome_media_received(video, _state(group_id=GID), session, bot)
    assert (group.welcome_media_id, group.welcome_media_type) == ("v1", "video")
    anim = _text(
        None, photo=None, video=None, animation=SimpleNamespace(file_id="a1"), caption=None
    )
    await panel.welcome_media_received(anim, _state(group_id=GID), session, bot)
    assert (group.welcome_media_id, group.welcome_media_type) == ("a1", "animation")


# ── welcome preview ─────────────────────────────────────────────────────────────


async def test_welcome_preview_without_a_welcome_says_so(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_welcome_preview(_query(f"wp:{GID}"), bot, session)
    assert [("cb_answer", (t("welcome_preview_none", "en"), False))] == RECORDED
    bot.send_message.assert_not_awaited()


async def test_welcome_preview_sends_the_text_to_the_admin_in_private(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session, welcome_message="Welcome to {title}")
    await panel.cb_welcome_preview(_query(f"wp:{GID}"), bot, session)
    targets = [c.args[0] for c in bot.send_message.await_args_list]
    assert targets == [ADMIN, ADMIN]
    assert bot.send_message.await_args_list[0].args[1] == t("welcome_preview_header", "en")
    assert "Welcome to G" in bot.send_message.await_args_list[1].args[1]


async def test_welcome_preview_sends_the_saved_photo_with_its_caption(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session, welcome_message="Hi", welcome_media_id="p1", welcome_media_type="photo")
    await panel.cb_welcome_preview(_query(f"wp:{GID}"), bot, session)
    bot.send_photo.assert_awaited_once()
    assert bot.send_photo.await_args.args[1] == "p1"


async def test_welcome_preview_refused_for_a_non_admin(session: AsyncSession, bot: Any) -> None:
    await _group(session, welcome_message="Hi")
    await panel.cb_welcome_preview(_query(f"wp:{GID}", uid=PLAIN), bot, session)
    bot.send_message.assert_not_awaited()
    assert RECORDED == [("cb_answer", ("⛔", False))]
