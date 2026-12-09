"""/verify endpoint validatsiyasi + Telegram amallar (approve/restrict/kick, mock bot)."""

from unittest.mock import AsyncMock

import httpx2
import pytest

from tests.conftest import TEST_BOT_ID, make_init_data
from vectorguard.config import settings
from vectorguard.modules.verification.infrastructure.verification import approve_join, decline_join
from vectorguard.shared.infrastructure.member_actions import kick_member, restrict_member

GID = -1001234500000


# ── /verify validatsiya qatlamlari (client fixture conftest'da) ──────────────


async def test_verify_unknown_bot_id(client: httpx2.AsyncClient):
    r = await client.post(
        "/verify",
        json={
            "init_data": "x",
            "chat_id": 1,
            "bot_id": 999999999,
            "nonce": "n",
            "slide_ms": 500,
        },
    )
    assert r.status_code == 400  # tanish bo'lmagan bot_id


async def test_verify_invalid_initdata(client: httpx2.AsyncClient):
    real_bot_id = int(settings.bot_token.split(":", 1)[0])
    r = await client.post(
        "/verify",
        json={
            "init_data": "bad=data",
            "chat_id": 1,
            "bot_id": real_bot_id,
            "nonce": "n",
            "slide_ms": 500,
        },
    )
    assert r.status_code == 401  # HMAC yaroqsiz


async def test_verify_too_fast(client: httpx2.AsyncClient):
    real_bot_id = int(settings.bot_token.split(":", 1)[0])
    init = make_init_data(settings.bot_token)
    r = await client.post(
        "/verify",
        json={
            "init_data": init,
            "chat_id": 1,
            "bot_id": real_bot_id,
            "nonce": "n",
            "slide_ms": 10,  # min_slide_ms dan tez → bot shubhasi
        },
    )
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
    import vectorguard.shared.infrastructure.core.registry as registry

    monkeypatch.setattr(registry, "_bots", {})  # bot yo'q
    assert await approve_join(TEST_BOT_ID, GID, 555) is False


# ── A1: server-авторитет challenge (math) ────────────────────────────────────

REAL_BOT = int(settings.bot_token.split(":", 1)[0])


async def _seed_pending(nonce: str, answer: int | None):
    """StaticPool in-memory DB — bir xil ulanish, bir xil loop (endpoint to'g'ridan)."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    from vectorguard.shared.infrastructure.db.models import Base, Group, JoinRequest

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with factory() as s:
        s.add(Group(id=GID, title="T"))
        s.add(
            JoinRequest(
                group_id=GID,
                bot_id=REAL_BOT,
                user_id=555,
                full_name="T",
                query_id="q-" + nonce,
                nonce=nonce,
                status="pending",
                challenge_answer=answer,
            )
        )
        await s.commit()
    return engine, factory


async def test_verify_wrong_answer_rejected(monkeypatch: pytest.MonkeyPatch):
    from fastapi import HTTPException

    import vectorguard.modules.verification.presentation.routes as vmod

    engine, factory = await _seed_pending("nn-wrong", 12)
    monkeypatch.setattr(vmod, "async_session_factory", factory)
    body = vmod.VerifyRequest(
        init_data=make_init_data(settings.bot_token),
        chat_id=GID,
        bot_id=REAL_BOT,
        nonce="nn-wrong",
        slide_ms=500,
        answer=99,  # noto'g'ri
    )
    with pytest.raises(HTTPException) as e:
        await vmod.verify(body)
    assert e.value.status_code == 403
    await engine.dispose()


async def test_verify_missing_answer_rejected(monkeypatch: pytest.MonkeyPatch):
    from fastapi import HTTPException

    import vectorguard.modules.verification.presentation.routes as vmod

    engine, factory = await _seed_pending("nn-missing", 12)
    monkeypatch.setattr(vmod, "async_session_factory", factory)
    body = vmod.VerifyRequest(
        init_data=make_init_data(settings.bot_token),
        chat_id=GID,
        bot_id=REAL_BOT,
        nonce="nn-missing",
        slide_ms=500,  # answer=None
    )
    with pytest.raises(HTTPException) as e:
        await vmod.verify(body)
    assert e.value.status_code == 403
    await engine.dispose()


async def test_join_request_generates_math_challenge(session, mock_bot):
    import types

    from sqlalchemy import select

    from vectorguard.modules.join_request.presentation.handlers import handle_join_request
    from vectorguard.shared.infrastructure.db.models import JoinRequest

    mock_bot.id = TEST_BOT_ID
    gid = -1009999000
    event = types.SimpleNamespace(
        query_id="qq1",
        chat=types.SimpleNamespace(id=gid, title="G"),
        from_user=types.SimpleNamespace(id=777, username="u", first_name="F", last_name=None),
        send_webapp=AsyncMock(),
    )
    await handle_join_request(event, mock_bot, session)
    row = (
        await session.execute(select(JoinRequest).where(JoinRequest.user_id == 777))
    ).scalar_one()
    assert row.challenge_answer is not None  # math default → server challenge yaratildi
    assert row.status == "pending"
    event.send_webapp.assert_awaited_once()
    url = event.send_webapp.await_args.kwargs["web_app_url"]
    assert "mode=math" in url and "q=" in url
