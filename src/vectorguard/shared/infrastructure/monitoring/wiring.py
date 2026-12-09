"""Real dependencies for the heartbeat and for Sentry: the main bot, the database, Redis, HTTP.

Settings used: BOT_TOKEN (main bot), HC_PING_KEY and HC_SLUG (Healthchecks), REDIS_URL (optional
readiness check), SENTRY_DSN (optional error reporting). With none of these set, nothing is sent.
"""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from aiogram import Bot
from sqlalchemy import text

from vectorguard.config import settings
from vectorguard.shared.infrastructure.core.registry import get_bot
from vectorguard.shared.infrastructure.db import async_session_factory
from vectorguard.shared.infrastructure.monitoring.heartbeat import Heartbeat, Pinger

log = logging.getLogger(__name__)


async def _http_get(url: str) -> None:
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session, session.get(url) as response:
        response.raise_for_status()


def main_bot_id() -> int:
    return int(settings.bot_token.split(":", 1)[0])


def build_heartbeat() -> Heartbeat:
    main: Bot | None = get_bot(main_bot_id())

    async def get_me() -> object:
        if main is None:
            raise RuntimeError("main bot is not registered")
        return await main.get_me()

    async def check_db() -> None:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))

    check_redis = None
    if settings.redis_url:

        async def check_redis() -> None:
            import redis.asyncio as redis_asyncio

            client = cast(Any, redis_asyncio).from_url(settings.redis_url)
            try:
                await client.ping()
            finally:
                await client.aclose()

    pinger = Pinger(settings.hc_ping_key, settings.hc_slug, send=_http_get)
    return Heartbeat(get_me=get_me, check_db=check_db, check_redis=check_redis, pinger=pinger)


def init_sentry() -> bool:
    """Starts Sentry when SENTRY_DSN is set. Returns whether it was started."""
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.0)
    log.info("sentry started")
    return True
