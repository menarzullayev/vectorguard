"""Umumiy test fixtures — in-memory DB va mock bot (Telegram API chaqirmasdan)."""

import hashlib
import hmac
import json
import os
import time
import urllib.parse
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

import httpx2
import pytest
import pytest_asyncio
from fastapi import FastAPI
from hypothesis import HealthCheck, settings
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

import vectorguard.shared.infrastructure.core.registry as registry
from tests.db_fixtures import db_engine, db_schema, db_session
from tests.db_marker import pytest_addoption, pytest_collection_modifyitems, pytest_configure
from vectorguard.shared.infrastructure.db.models import Base

__all__ = [
    "db_engine",
    "db_schema",
    "db_session",
    "pytest_addoption",
    "pytest_collection_modifyitems",
    "pytest_configure",
]

TEST_BOT_ID = 111222333
TEST_BOT_TOKEN = f"{TEST_BOT_ID}:AAtest-token-for-hmac-checks-only"


@pytest.fixture(scope="session")
def db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """The matrix leg's URL (DATABASE_URL); locally a temp SQLite file, never a shared server."""
    return (
        os.environ.get("DATABASE_URL")
        or f"sqlite+aiosqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    )


@pytest.fixture(scope="session")
def db_metadata() -> MetaData:
    return Base.metadata


@pytest_asyncio.fixture
async def db_clean(db_engine: AsyncEngine, db_metadata: MetaData) -> AsyncGenerator[None]:
    """Empties every table before and after a DB test. Code under test may commit through the app's
    own session factory, which the rollback of db_session does not reach, and tests that do not use
    a DB fixture may leave such rows behind; this keeps DB tests independent."""

    async def _clear() -> None:
        async with db_engine.begin() as conn:
            for table in reversed(db_metadata.sorted_tables):
                await conn.execute(table.delete())

    await _clear()
    yield
    await _clear()


@pytest_asyncio.fixture
async def session(db_clean: None, db_session: AsyncSession) -> AsyncGenerator[AsyncSession]:
    """Per-test session on the db_session fixtures (rolled back at the end of each test)."""
    yield db_session


@pytest.fixture(scope="session")
def app() -> FastAPI:
    """The FastAPI app, built once per session (routers attach globally)."""
    from vectorguard.api.app import create_app

    return create_app()


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx2.AsyncClient]:
    """Requests run on the test's own event loop, so DB connections from the db fixtures work."""
    from vectorguard.shared.infrastructure.db import engine as app_engine

    await app_engine.dispose()  # pooled connections from an earlier test's loop cannot be reused
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.app = app  # tests read client.app.state
        yield c
    await app_engine.dispose()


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
