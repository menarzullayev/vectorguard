"""Panel callbacks (modules/panel/presentation): /panel, group open, locks, lock toggle, stats,
and the PanelAuthMiddleware gate.

The handlers check `isinstance(query.message, Message)`, so the fakes subclass the real aiogram
types. Their send/edit/answer methods record calls into RECORDED instead of calling Telegram.
"""

from typing import Any

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.shared.infrastructure.db.models import Group, Lock

GID = -1004700
ADMIN = 4701
PLAIN = 4702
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
        RECORDED.append(("cb_answer", text))


@pytest.fixture(autouse=True)
def _clear_recorded() -> None:
    RECORDED.clear()


@pytest.fixture
def bot() -> Any:
    from unittest.mock import AsyncMock

    b = AsyncMock()
    b.id = 111222333

    async def member(chat_id: int, user_id: int) -> Any:
        from types import SimpleNamespace

        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


def _user(uid: int) -> User:
    return User.model_construct(id=uid, is_bot=False, first_name="U", language_code="en")


def _group_chat() -> Chat:
    return Chat.model_construct(id=GID, type="supergroup", title="G")


def _query(data: str, uid: int = ADMIN, with_message: bool = True) -> FakeCallback:
    message = (
        FakeMessage.model_construct(chat=_group_chat(), from_user=_user(uid), text="panel")
        if with_message
        else None
    )
    return FakeCallback.model_construct(
        id="cbq", from_user=_user(uid), chat_instance="ci", data=data, message=message
    )


async def _group(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G", bot_present=True))
    await session.commit()


async def _lock_rows(session: AsyncSession, lock_type: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(Lock)
        .where(Lock.group_id == GID, Lock.lock_type == lock_type)
    )


# ── /panel ──────────────────────────────────────────────────────────────────────


async def test_panel_in_private_chat_lists_admin_groups(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    msg = FakeMessage.model_construct(
        chat=Chat.model_construct(id=ADMIN, type="private"),
        from_user=_user(ADMIN),
        text="/panel",
    )
    await panel.cmd_panel(msg, bot, session)
    assert [("answer", t("choose_group", "en"))] == RECORDED


async def test_panel_in_group_chat_is_ignored(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    msg = FakeMessage.model_construct(chat=_group_chat(), from_user=_user(ADMIN), text="/panel")
    await panel.cmd_panel(msg, bot, session)
    assert RECORDED == []


async def test_panel_for_user_without_admin_groups_says_so(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    msg = FakeMessage.model_construct(
        chat=Chat.model_construct(id=PLAIN, type="private"),
        from_user=_user(PLAIN),
        text="/panel",
    )
    await panel.cmd_panel(msg, bot, session)
    assert [("answer", t("no_groups", "en"))] == RECORDED


# ── group open / locks / stats ──────────────────────────────────────────────────


async def test_group_open_by_admin_shows_panel(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_group(_query(f"g:{GID}"), bot, session)
    assert RECORDED[0][0] == "edit_text"
    assert RECORDED[0][1] == t("panel_title", "en", title="G")
    assert RECORDED[-1] == ("cb_answer", None)


async def test_group_open_by_non_admin_is_refused(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_group(_query(f"g:{GID}", uid=PLAIN), bot, session)
    assert RECORDED == [("cb_answer", "⛔")]


async def test_locks_panel_shows_locks_title_for_admin(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_locks(_query(f"p:locks:{GID}"), bot, session)
    assert RECORDED[0] == ("edit_text", t("locks_panel_title", "en"))


async def test_locks_panel_refused_for_non_admin(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_locks(_query(f"p:locks:{GID}", uid=PLAIN), bot, session)
    assert RECORDED == [("cb_answer", "⛔")]


async def test_lock_toggle_adds_then_removes_the_lock(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_lock_toggle(_query(f"lk:{GID}:sticker"), bot, session)
    assert await _lock_rows(session, "sticker") == 1
    await panel.cb_lock_toggle(_query(f"lk:{GID}:sticker"), bot, session)
    assert await _lock_rows(session, "sticker") == 0


async def test_lock_toggle_refused_for_non_admin_changes_nothing(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    await panel.cb_lock_toggle(_query(f"lk:{GID}:sticker", uid=PLAIN), bot, session)
    assert await _lock_rows(session, "sticker") == 0
    assert RECORDED == [("cb_answer", "⛔")]


async def test_stats_panel_edits_with_stats_body(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await panel.cb_stats(_query(f"p:stats:{GID}"), session)
    assert RECORDED[0][0] == "edit_text"
    assert RECORDED[0][1].strip() != ""


# ── PanelAuthMiddleware ─────────────────────────────────────────────────────────


async def test_middleware_blocks_panel_callback_from_non_admin(bot: Any) -> None:
    reached: list[str] = []

    async def handler(event: Any, data: dict[str, Any]) -> None:
        reached.append("handler")

    mw = panel.PanelAuthMiddleware()
    await mw(handler, _query(f"p:locks:{GID}", uid=PLAIN), {"bot": bot})
    assert reached == []
    assert RECORDED == [("cb_answer", "⛔")]


async def test_middleware_passes_panel_callback_from_admin(bot: Any) -> None:
    reached: list[str] = []

    async def handler(event: Any, data: dict[str, Any]) -> None:
        reached.append("handler")

    mw = panel.PanelAuthMiddleware()
    await mw(handler, _query(f"p:locks:{GID}"), {"bot": bot})
    assert reached == ["handler"]


async def test_middleware_fails_closed_on_unparseable_panel_callback(bot: Any) -> None:
    reached: list[str] = []

    async def handler(event: Any, data: dict[str, Any]) -> None:
        reached.append("handler")

    mw = panel.PanelAuthMiddleware()
    await mw(handler, _query("p:locks:not-a-number"), {"bot": bot})
    assert reached == []
    assert RECORDED == [("cb_answer", "⛔")]


async def test_middleware_lets_home_through_without_admin_check(bot: Any) -> None:
    reached: list[str] = []

    async def handler(event: Any, data: dict[str, Any]) -> None:
        reached.append("handler")

    mw = panel.PanelAuthMiddleware()
    await mw(handler, _query("g:home", uid=PLAIN), {"bot": bot})
    assert reached == ["handler"]
    bot.get_chat_member.assert_not_called()
