"""Security config commands (modules/security/presentation): captcha mode, antiraid, antiflood.

Each command is checked for: a non-admin is refused and nothing changes; bad arguments get the usage
reply and nothing changes; valid arguments are stored on the group and confirmed. Real handler calls
against the DB fixtures; the admin check goes through the bot mock (no Telegram call).
"""

from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.antiraid.application.antiraid import antiraid
from vectorguard.modules.security.presentation import handlers as sec
from vectorguard.shared.infrastructure.antiflood import flood_config
from vectorguard.shared.infrastructure.db.models import Group

GID = -1004500
ADMIN = 4501
PLAIN = 4502


def _msg(text: str, uid: int = ADMIN) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        reply_to_message=None,
        sender_chat=None,
        answer=AsyncMock(),
    )


@pytest.fixture
def admin(mock_bot: AsyncMock) -> AsyncMock:
    async def member(chat_id: int, user_id: int) -> SimpleNamespace:
        return SimpleNamespace(status="administrator" if user_id == ADMIN else "member")

    mock_bot.get_chat_member = AsyncMock(side_effect=member)
    return mock_bot


async def _group(session: AsyncSession, **kw: object) -> Group:
    g = Group(id=GID, title="G", **kw)
    session.add(g)
    await session.commit()
    return g


@pytest.fixture(autouse=True)
def _reset_antiraid() -> Iterator[None]:
    yield
    antiraid.deactivate(GID)


# ── /captchamode ────────────────────────────────────────────────────────────────


async def test_captchamode_non_admin_is_refused(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session, captcha_mode="math")
    msg = _msg("/captchamode button", uid=PLAIN)
    await sec.cmd_captchamode(msg, admin, session)
    await session.refresh(g)
    assert g.captcha_mode == "math"
    msg.answer.assert_awaited_once_with(t("only_admin", "en"))


async def test_captchamode_bad_mode_gets_usage_and_keeps_setting(
    session: AsyncSession, admin: AsyncMock
) -> None:
    g = await _group(session, captcha_mode="math")
    msg = _msg("/captchamode hologram")
    await sec.cmd_captchamode(msg, admin, session)
    await session.refresh(g)
    assert g.captcha_mode == "math"
    msg.answer.assert_awaited_once_with(t("captchamode_usage", "en"))


async def test_captchamode_valid_mode_is_stored_lowercased(
    session: AsyncSession, admin: AsyncMock
) -> None:
    g = await _group(session, captcha_mode="math")
    msg = _msg("/captchamode Button")
    await sec.cmd_captchamode(msg, admin, session)
    await session.refresh(g)
    assert g.captcha_mode == "button"
    msg.answer.assert_awaited_once_with(t("captchamode_set", "en", mode="button"))


# ── /antiraid and /autoantiraid ─────────────────────────────────────────────────


async def test_antiraid_on_with_duration_activates_for_that_long(
    session: AsyncSession, admin: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/antiraid 30m")
    await sec.cmd_antiraid(msg, admin, session)
    assert 29 * 60 <= antiraid.seconds_left(GID) <= 30 * 60
    msg.answer.assert_awaited_once()


async def test_antiraid_invalid_argument_does_not_activate(
    session: AsyncSession, admin: AsyncMock
) -> None:
    await _group(session)
    msg = _msg("/antiraid soon")
    await sec.cmd_antiraid(msg, admin, session)
    assert antiraid.seconds_left(GID) == 0  # no silent default
    msg.answer.assert_awaited_once_with(t("antiraid_usage", "en"))


async def test_antiraid_off_deactivates(session: AsyncSession, admin: AsyncMock) -> None:
    await _group(session)
    antiraid.activate(GID, 10)
    await sec.cmd_antiraid(_msg("/antiraid off"), admin, session)
    assert antiraid.seconds_left(GID) == 0


async def test_autoantiraid_sets_the_group_flag(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session, antiraid_auto=False)
    await sec.cmd_autoantiraid(_msg("/autoantiraid on"), admin, session)
    await session.refresh(g)
    assert g.antiraid_auto is True
    await sec.cmd_autoantiraid(_msg("/autoantiraid maybe"), admin, session)
    await session.refresh(g)
    assert g.antiraid_auto is True  # unchanged by a bad argument


# ── antiflood ───────────────────────────────────────────────────────────────────


async def test_setflood_clamps_to_3_to_100(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session)
    await sec.cmd_setflood(_msg("/setflood 2"), admin, session)
    await session.refresh(g)
    assert g.flood_max == 3
    await sec.cmd_setflood(_msg("/setflood 500"), admin, session)
    await session.refresh(g)
    assert g.flood_max == 100


async def test_setflood_non_numeric_is_usage(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session, flood_max=10)
    msg = _msg("/setflood many")
    await sec.cmd_setflood(msg, admin, session)
    await session.refresh(g)
    assert g.flood_max == 10
    msg.answer.assert_awaited_once_with(t("setflood_usage", "en"))


async def test_setfloodmode_only_known_actions(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session, flood_action="mute")
    await sec.cmd_setfloodmode(_msg("/setfloodmode kick"), admin, session)
    await session.refresh(g)
    assert g.flood_action == "kick"
    await sec.cmd_setfloodmode(_msg("/setfloodmode shout"), admin, session)
    await session.refresh(g)
    assert g.flood_action == "kick"


async def test_setfloodtimer_stores_whole_minutes(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session)
    await sec.cmd_setfloodtimer(_msg("/setfloodtimer 5m"), admin, session)
    await session.refresh(g)
    assert g.flood_mute == 5
    msg = _msg("/setfloodtimer soon")
    await sec.cmd_setfloodtimer(msg, admin, session)
    await session.refresh(g)
    assert g.flood_mute == 5
    msg.answer.assert_awaited_once_with(t("setfloodtimer_usage", "en"))


async def test_clearflood_resets_all_four_fields(session: AsyncSession, admin: AsyncMock) -> None:
    g = await _group(session, flood_max=7, flood_window=20, flood_mute=3, flood_action="ban")
    await sec.cmd_clearflood(_msg("/clearflood"), admin, session)
    await session.refresh(g)
    assert (g.flood_max, g.flood_window, g.flood_mute, g.flood_action) == (None, None, None, None)


async def test_flood_config_reads_the_new_value_after_a_change(
    session: AsyncSession, admin: AsyncMock
) -> None:
    await _group(session, flood_max=7)
    assert (await flood_config.get(session, GID))[0] == 7  # fills the cache
    await sec.cmd_setflood(_msg("/setflood 9"), admin, session)
    assert (await flood_config.get(session, GID))[0] == 9  # the cache was invalidated
