"""Anti-flood middleware + admin cache."""

import types
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat, Message
from aiogram.types import User as TgUser

from tests.conftest import TEST_BOT_ID
from vectorguard.shared.infrastructure.antiflood import (
    AdminCache,
    AntiFloodMiddleware,
    _is_group_user_msg,
)


def _event(chat_id: int = -100, user_id: int = 5) -> types.SimpleNamespace:
    """_check uchun duck-typed event (isinstance tekshirmaydi)."""
    return types.SimpleNamespace(
        chat=types.SimpleNamespace(id=chat_id, type="supergroup"),
        from_user=types.SimpleNamespace(
            id=user_id, is_bot=False, first_name="U", language_code="uz"
        ),
    )


class _Lim:
    def __init__(self, allow: bool) -> None:
        self.allow = allow

    async def hit(self, key: str, max_hits=None, window_sec=None) -> bool:
        return self.allow


class _Adm:
    def __init__(self, v: bool) -> None:
        self.v = v

    async def is_admin(self, bot: object, chat: int, user: int) -> bool:
        return self.v


# ── Middleware qaror logikasi ────────────────────────────────────────────────


async def test_flood_mutes_non_admin(mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    mock_bot.id = TEST_BOT_ID
    monkeypatch.setattr(
        "vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim(False)
    )  # flood!
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm(False))
    await AntiFloodMiddleware()._check(_event(), mock_bot, None)
    mock_bot.restrict_chat_member.assert_awaited_once()
    kwargs = mock_bot.restrict_chat_member.await_args.kwargs
    assert kwargs.get("until_date") is not None  # vaqtinchalik mute


async def test_admin_not_muted(mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    mock_bot.id = TEST_BOT_ID
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim(False))
    monkeypatch.setattr(
        "vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm(True)
    )  # admin
    await AntiFloodMiddleware()._check(_event(), mock_bot, None)
    mock_bot.restrict_chat_member.assert_not_awaited()


async def test_within_limit_no_mute(mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    mock_bot.id = TEST_BOT_ID
    monkeypatch.setattr(
        "vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim(True)
    )  # limit ichida
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm(False))
    await AntiFloodMiddleware()._check(_event(), mock_bot, None)
    mock_bot.restrict_chat_member.assert_not_awaited()


async def test_flood_failopen_on_limiter_error(
    mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
):
    """Limiter (Redis) uzilsa → crash yo'q, mute yo'q (fail-open, xabar bloklanmaydi)."""

    class _Boom:
        async def hit(self, key: str, max_hits=None, window_sec=None) -> bool:
            raise RuntimeError("redis down")

    mock_bot.id = TEST_BOT_ID
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Boom())
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm(False))
    await AntiFloodMiddleware()._check(_event(), mock_bot, None)
    mock_bot.restrict_chat_member.assert_not_awaited()


async def test_flood_notify_escapes_name(mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    """Flood xabaridagi ism HTML-escape qilinadi (parse_mode=HTML buzilmasin)."""
    mock_bot.id = TEST_BOT_ID
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim(False))
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm(False))
    ev = _event()
    ev.from_user.first_name = "<b>evil</b>"
    await AntiFloodMiddleware()._check(ev, mock_bot, None)
    call = mock_bot.send_message.await_args
    text = call.args[1] if len(call.args) > 1 else call.kwargs.get("text", "")
    assert "&lt;b&gt;evil" in text  # escape qilingan
    assert "<b>evil</b>" not in text  # xom HTML kirmadi


# ── Guruh filtri (isinstance) ────────────────────────────────────────────────


def test_is_group_user_msg_filters():
    d = datetime.now(UTC)
    grp = Message.model_construct(
        message_id=1,
        date=d,
        chat=Chat(id=-1, type="supergroup"),
        from_user=TgUser(id=5, is_bot=False, first_name="U"),
    )
    priv = Message.model_construct(
        message_id=2,
        date=d,
        chat=Chat(id=7, type="private"),
        from_user=TgUser(id=5, is_bot=False, first_name="U"),
    )
    botmsg = Message.model_construct(
        message_id=3,
        date=d,
        chat=Chat(id=-1, type="group"),
        from_user=TgUser(id=5, is_bot=True, first_name="B"),
    )
    assert _is_group_user_msg(grp) is True
    assert _is_group_user_msg(priv) is False  # private
    assert _is_group_user_msg(botmsg) is False  # bot


async def test_middleware_skips_private(mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim(False))
    called = {"h": False}

    async def handler(event: object, data: dict) -> str:
        called["h"] = True
        return "ok"

    priv = Message.model_construct(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=7, type="private"),
        from_user=TgUser(id=5, is_bot=False, first_name="U"),
    )
    r = await AntiFloodMiddleware()(handler, priv, {"bot": mock_bot})
    assert r == "ok" and called["h"]  # handler chaqirildi (bloklanmadi)
    mock_bot.restrict_chat_member.assert_not_awaited()  # private → flood tekshirilmadi


# ── AdminCache ───────────────────────────────────────────────────────────────


async def test_admin_cache_fail_open(mock_bot: AsyncMock):
    mock_bot.get_chat_administrators = AsyncMock(side_effect=Exception("api down"))
    ac = AdminCache()
    # API xato + kesh yo'q → True (fail-open: noaniqda mute QILMAYMIZ)
    assert await ac.is_admin(mock_bot, -100, 5) is True


async def test_admin_cache_caches(mock_bot: AsyncMock):
    admin = types.SimpleNamespace(user=types.SimpleNamespace(id=9))
    mock_bot.get_chat_administrators = AsyncMock(return_value=[admin])
    ac = AdminCache(ttl=300)
    assert await ac.is_admin(mock_bot, -100, 9) is True
    assert await ac.is_admin(mock_bot, -100, 5) is False
    assert mock_bot.get_chat_administrators.await_count == 1  # keshlangan (1 marta so'raldi)
