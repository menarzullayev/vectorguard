"""P5 — welcome/goodbye enable toggles (matn saqlanadi, yuborish toggle)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.admin_ux.application.rose_import import rose_to_import
from vectorguard.modules.admin_ux.presentation.handlers import _apply_import, _build_export
from vectorguard.modules.filters.presentation.handlers import (
    cmd_goodbye_toggle,
    cmd_welcome_toggle,
)
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.presentation.welcome import deliver_welcome


def _msg(gid: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="T"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text=text,
        answer=AsyncMock(),
        message_id=1,
    )


async def test_welcome_toggle(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9700
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache.pop(gid, None)
    await cmd_welcome_toggle(_msg(gid, "/welcome off"), mock_bot, session)
    g = await session.get(Group, gid)
    assert g is not None and g.welcome_enabled is False
    await cmd_welcome_toggle(_msg(gid, "/welcome on"), mock_bot, session)
    await session.refresh(g)
    assert g.welcome_enabled is True


async def test_goodbye_toggle(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9701
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache.pop(gid, None)
    await cmd_goodbye_toggle(_msg(gid, "/goodbye off"), mock_bot, session)
    g = await session.get(Group, gid)
    assert g is not None and g.goodbye_enabled is False


async def test_welcome_disabled_not_delivered(mock_bot: AsyncMock):
    """welcome_enabled=False → deliver_welcome hech narsa yubormaydi (matn saqlangan bo'lsa ham)."""
    g = Group(id=-9702, title="T", welcome_message="Hi", welcome_enabled=False)
    await deliver_welcome(1, -9702, {"id": 5, "first_name": "U"}, g)  # erta qaytadi, xato yo'q


def test_rose_greeting_toggles():
    rose = {
        "bot_id": 1,
        "version": 2,
        "data": {
            "greetings": {
                "welcome": {"text": "Hi"},
                "should_welcome": False,
                "goodbye": {"text": "Bye"},
                "should_goodbye": True,
            }
        },
    }
    g = rose_to_import(rose)["group"]
    assert g["welcome_message"] == "Hi" and g["welcome_enabled"] is False
    assert g["goodbye_text"] == "Bye" and g["goodbye_enabled"] is True


async def test_greeting_toggle_export_import(session: AsyncSession):
    src = Group(id=-9710, title="S", welcome_enabled=False, goodbye_enabled=False)
    session.add(src)
    await session.commit()
    data = await _build_export(session, src)
    assert data["group"]["welcome_enabled"] is False and data["group"]["goodbye_enabled"] is False
    dst = Group(id=-9711, title="D")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, data)
    assert dst.welcome_enabled is False and dst.goodbye_enabled is False
