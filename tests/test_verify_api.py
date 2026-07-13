"""/verify endpoint validatsiyasi + Telegram amallar (approve/restrict/kick, mock bot)."""

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TEST_BOT_ID, make_init_data
from vectorguard.config import settings
from vectorguard.services.verification import (
    approve_join,
    decline_join,
    kick_member,
    restrict_member,
)

GID = -1001234500000


# ── /verify validatsiya qatlamlari (client fixture conftest'da) ──────────────

def test_verify_unknown_bot_id(client: TestClient):
    r = client.post("/verify", json={
        "init_data": "x", "chat_id": 1, "bot_id": 999999999, "nonce": "n", "slide_ms": 500,
    })
    assert r.status_code == 400  # tanish bo'lmagan bot_id


def test_verify_invalid_initdata(client: TestClient):
    real_bot_id = int(settings.bot_token.split(":", 1)[0])
    r = client.post("/verify", json={
        "init_data": "bad=data", "chat_id": 1, "bot_id": real_bot_id,
        "nonce": "n", "slide_ms": 500,
    })
    assert r.status_code == 401  # HMAC yaroqsiz


def test_verify_too_fast(client: TestClient):
    real_bot_id = int(settings.bot_token.split(":", 1)[0])
    init = make_init_data(settings.bot_token)
    r = client.post("/verify", json={
        "init_data": init, "chat_id": 1, "bot_id": real_bot_id,
        "nonce": "n", "slide_ms": 10,  # min_slide_ms dan tez → bot shubhasi
    })
    assert r.status_code == 429


# ── Telegram amallar (mock bot orqali) ───────────────────────────────────────

async def test_approve_join_calls_telegram(mock_bot: AsyncMock):
    ok = await approve_join(TEST_BOT_ID, GID, 555)
    assert ok is True
    mock_bot.approve_chat_join_request.assert_awaited_once()


async def test_approve_already_participant_is_success(mock_bot: AsyncMock):
    """USER_ALREADY_PARTICIPANT xatosi muvaffaqiyat deb qabul qilinadi."""
    from aiogram.exceptions import TelegramBadRequest

    mock_bot.approve_chat_join_request.side_effect = TelegramBadRequest(
        method=None, message="Bad Request: USER_ALREADY_PARTICIPANT"
    )
    ok = await approve_join(TEST_BOT_ID, GID, 555)
    assert ok is True  # xato emas — foydalanuvchi allaqachon ichkarida


async def test_decline_hide_requester_missing_is_success(mock_bot: AsyncMock):
    from aiogram.exceptions import TelegramBadRequest

    mock_bot.decline_chat_join_request.side_effect = TelegramBadRequest(
        method=None, message="Bad Request: HIDE_REQUESTER_MISSING"
    )
    assert await decline_join(TEST_BOT_ID, GID, 555) is True


async def test_restrict_mute_and_unmute(mock_bot: AsyncMock):
    await restrict_member(TEST_BOT_ID, GID, 555, can_send=False)
    await restrict_member(TEST_BOT_ID, GID, 555, can_send=True)
    assert mock_bot.restrict_chat_member.await_count == 2


async def test_kick_is_ban_then_unban(mock_bot: AsyncMock):
    ok = await kick_member(TEST_BOT_ID, GID, 555)
    assert ok is True
    mock_bot.ban_chat_member.assert_awaited_once()
    mock_bot.unban_chat_member.assert_awaited_once()


async def test_unknown_bot_returns_false(monkeypatch: pytest.MonkeyPatch):
    import vectorguard.core.registry as registry

    monkeypatch.setattr(registry, "_bots", {})  # bot yo'q
    assert await approve_join(TEST_BOT_ID, GID, 555) is False
