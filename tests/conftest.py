"""Umumiy test fixtures — in-memory DB va mock bot (Telegram API chaqirmasdan)."""

import hashlib
import hmac
import json
import os
import time
import urllib.parse
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from hypothesis import HealthCheck, settings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import vectorguard.core.registry as registry
from vectorguard.db.models import Base

TEST_BOT_ID = 111222333
TEST_BOT_TOKEN = f"{TEST_BOT_ID}:AAtest-token-for-hmac-checks-only"


@pytest_asyncio.fixture
async def session() -> AsyncGenerator[AsyncSession]:
    """Har test uchun toza in-memory SQLite sessiyasi."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest.fixture(scope="session")
def client():  # type: ignore[no-untyped-def]
    """FastAPI TestClient — session bo'yicha bir marta (routerlar global attach)."""
    from fastapi.testclient import TestClient

    from vectorguard.api.app import create_app

    return TestClient(create_app())


@pytest.fixture
def mock_bot(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """registry.get_bot → mock Bot (barcha Telegram chaqiruvlari sxta True)."""
    bot = AsyncMock()
    bot.approve_chat_join_request = AsyncMock(return_value=True)
    bot.decline_chat_join_request = AsyncMock(return_value=True)
    bot.restrict_chat_member = AsyncMock(return_value=True)
    bot.ban_chat_member = AsyncMock(return_value=True)
    bot.unban_chat_member = AsyncMock(return_value=True)
    bot.send_message = AsyncMock()
    bot.send_chat_join_request_web_app = AsyncMock(return_value=True)
    monkeypatch.setattr(registry, "_bots", {TEST_BOT_ID: bot})
    return bot


def make_init_data(token: str, user_id: int = 555, **extra: object) -> str:
    """Haqiqiy Telegram initData yasaydi (to'g'ri HMAC imzo bilan)."""
    user = json.dumps({"id": user_id, "first_name": "Test", "username": "tester"})
    # auth_date default = hozir (freshness tekshiruvi o'tishi uchun); test eski sana bersa
    # extra orqali ustidan yozadi (staleness testi).
    params: dict[str, str] = {"user": user, "auth_date": str(int(time.time()))}
    params.update({k: str(v) for k, v in extra.items()})
    check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    h = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode({**params, "hash": h})


# Hypothesis profile (0008.83): deterministic, bounded examples in CI.
settings.register_profile(
    "ci",
    max_examples=50,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
