"""Panel setting callbacks (modules/panel/presentation): the on/off toggles (antiad, clean service,
filter links, admin error, anonymous admin), timeout, language, welcome/rules clear and the rules
prompt.

Each toggle is checked for: an admin flips the stored flag and the panel is redrawn; a second press
flips it back; a non-admin is refused and nothing is stored. Fakes subclass the real aiogram types
so the handlers' isinstance checks run for real.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.modules.panel.presentation.handlers import RulesFSM
from vectorguard.shared.infrastructure.db.models import Group

GID = -1004800
ADMIN = 4801
PLAIN = 4802
RECORDED: list[tuple[str, Any]] = []


class FakeMessage(Message):
    async def edit_text(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("edit_text", text))


class FakeCallback(CallbackQuery):
    async def answer(self, text: str | None = None, show_alert: bool = False, **_: Any) -> None:
        RECORDED.append(("cb_answer", text))


@pytest.fixture(autouse=True)
def _clear_recorded() -> None:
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
    return User.model_construct(id=uid, is_bot=False, first_name="U", language_code="en")


def _query(data: str, uid: int = ADMIN) -> FakeCallback:
    message = FakeMessage.model_construct(
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=_user(uid),
        text="panel",
    )
    return FakeCallback.model_construct(
        id="cbq", from_user=_user(uid), chat_instance="ci", data=data, message=message
    )


async def _group(session: AsyncSession, **flags: Any) -> Group:
    group = Group(
        id=GID,
        title="G",
        bot_present=True,
        antiad_enabled=False,
        clean_service=False,
        filter_links=False,
        admin_error=True,
        anon_admin=False,
        **flags,
    )
    session.add(group)
    await session.commit()
    return group


# ── on/off toggles ──────────────────────────────────────────────────────────────

TOGGLES = [
    pytest.param("ad", "antiad_enabled", panel.cb_antiad, id="antiad"),
    pytest.param("cs", "clean_service", panel.cb_clean, id="clean-service"),
    pytest.param("fl", "filter_links", panel.cb_links, id="filter-links"),
    pytest.param("ae", "admin_error", panel.cb_adminerror, id="admin-error"),
    pytest.param("aa", "anon_admin", panel.cb_anonadmin, id="anon-admin"),
]


@pytest.mark.parametrize(("prefix", "attr", "handler"), TOGGLES)
async def test_toggle_flips_flag_and_redraws_panel(
    session: AsyncSession, bot: Any, prefix: str, attr: str, handler: Any
) -> None:
    group = await _group(session)
    before = getattr(group, attr)
    await handler(_query(f"{prefix}:{GID}"), bot, session)
    assert getattr(group, attr) is not before
    assert RECORDED[0] == ("edit_text", t("panel_title", "en", title="G"))
    assert RECORDED[-1] == ("cb_answer", None)


@pytest.mark.parametrize(("prefix", "attr", "handler"), TOGGLES)
async def test_second_press_restores_the_flag(
    session: AsyncSession, bot: Any, prefix: str, attr: str, handler: Any
) -> None:
    group = await _group(session)
    before = getattr(group, attr)
    await handler(_query(f"{prefix}:{GID}"), bot, session)
    await handler(_query(f"{prefix}:{GID}"), bot, session)
    assert getattr(group, attr) is before


@pytest.mark.parametrize(("prefix", "attr", "handler"), TOGGLES)
async def test_non_admin_toggle_is_refused_and_stores_nothing(
    session: AsyncSession, bot: Any, prefix: str, attr: str, handler: Any
) -> None:
    group = await _group(session)
    before = getattr(group, attr)
    await handler(_query(f"{prefix}:{GID}", uid=PLAIN), bot, session)
    assert getattr(group, attr) is before
    assert RECORDED == [("cb_answer", "⛔")]


# ── timeout / language ─────────────────────────────────────────────────────────


async def test_timeout_set_stores_minutes_and_confirms(session: AsyncSession) -> None:
    group = await _group(session)
    await panel.cb_timeout_set(_query(f"ts:{GID}:15"), session)
    assert group.verify_timeout_min == 15
    assert RECORDED[0] == ("edit_text", t("timeout_set", "en", min=15))


async def test_timeout_panel_shows_current_minutes(session: AsyncSession) -> None:
    await _group(session)
    await panel.cb_timeout(_query(f"p:timeout:{GID}"), session)
    assert RECORDED[0] == ("edit_text", t("timeout_title", "en", min=5))


async def test_language_set_stores_the_chosen_code(session: AsyncSession) -> None:
    group = await _group(session)
    await panel.cb_lang_set(_query(f"ls:{GID}:uz"), session)
    assert group.language == "uz"
    assert RECORDED[0] == ("edit_text", t("lang_set", "en"))


# ── clears and rules ───────────────────────────────────────────────────────────


async def test_welcome_clear_removes_text_media_and_resets_state(session: AsyncSession) -> None:
    group = await _group(session, welcome_message="hi", welcome_media_id="f1")
    group.welcome_media_type = "photo"
    await session.commit()
    state = AsyncMock()
    await panel.cb_welcome_clear(_query(f"wc:{GID}"), state, session)
    assert group.welcome_message is None
    assert group.welcome_media_id is None
    assert group.welcome_media_type is None
    state.clear.assert_awaited_once()
    assert RECORDED[0] == ("edit_text", t("welcome_cleared", "en"))


async def test_rules_clear_removes_rules_text(session: AsyncSession) -> None:
    group = await _group(session, rules_text="be nice")
    state = AsyncMock()
    await panel.cb_rules_clear(_query(f"rc:{GID}"), state, session)
    assert group.rules_text is None
    state.clear.assert_awaited_once()
    assert RECORDED[0] == ("edit_text", t("rules_cleared", "en"))


async def test_rules_prompt_enters_rules_fsm_and_remembers_group(session: AsyncSession) -> None:
    await _group(session, rules_text="be nice")
    state = AsyncMock()
    await panel.cb_rules(_query(f"p:rules:{GID}"), state, session)
    state.set_state.assert_awaited_once_with(RulesFSM.waiting)
    state.update_data.assert_awaited_once_with(group_id=GID)
    assert RECORDED[0][0] == "edit_text"
    assert "be nice" in RECORDED[0][1]
