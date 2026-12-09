"""Pulse, readiness and Healthchecks pings for the API process (0007 monitoring).

One process, one check. The pulse calls get_me on the main bot every PULSE_SEC seconds from
startup, the first call at once, whether or not a Healthchecks key is set: a quiet webhook bot
makes no other Telegram calls. Readiness asks the database for real (SELECT 1 within
DB_TIMEOUT_SEC), checks Redis only when REDIS_URL is set, and needs a successful Telegram call
within READY_MAX_AGE_SEC. Healthchecks gets a normal ping while ready and /fail while not;
without a key nothing is sent. The ping URL carries the key and is never logged.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

log = logging.getLogger(__name__)

PULSE_SEC = 60.0
READY_MAX_AGE_SEC = 300.0
DB_TIMEOUT_SEC = 2.0


@dataclass(frozen=True)
class Readiness:
    ok: bool
    db: bool
    telegram_age_sec: float | None  # None: no successful Telegram call yet
    redis: bool | None  # None: REDIS_URL is not set, so Redis is not part of readiness

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "db": self.db,
            "telegram_age_sec": None
            if self.telegram_age_sec is None
            else round(self.telegram_age_sec, 1),
            "redis": self.redis,
        }


class Pinger:
    """Healthchecks: start, ping and fail on <base>/<key>/<slug>. Without a key: no requests."""

    def __init__(
        self,
        key: str,
        slug: str,
        send: Callable[[str], Awaitable[None]],
        base: str = "https://hc-ping.com",
    ) -> None:
        self._slug = slug
        self._send = send
        self._root = f"{base}/{key}/{slug}" if key else None  # the key lives only in this URL

    async def start(self) -> None:
        await self._call("/start")

    async def ping(self) -> None:
        await self._call("")

    async def fail(self) -> None:
        await self._call("/fail")

    async def _call(self, suffix: str) -> None:
        if self._root is None:
            return
        try:
            await self._send(f"{self._root}{suffix}?create=1")
        except Exception as exc:  # the URL is never logged, only the check slug and the error type
            log.warning("healthchecks %s%s failed: %s", self._slug, suffix, type(exc).__name__)


async def _probe(check: Callable[[], Awaitable[object]]) -> bool:
    try:
        await asyncio.wait_for(check(), timeout=DB_TIMEOUT_SEC)
    except Exception as exc:
        log.warning("readiness probe failed: %s", type(exc).__name__)
        return False
    return True


class Heartbeat:
    def __init__(
        self,
        *,
        get_me: Callable[[], Awaitable[object]],
        check_db: Callable[[], Awaitable[object]],
        check_redis: Callable[[], Awaitable[object]] | None,
        pinger: Pinger,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._get_me = get_me
        self._check_db = check_db
        self._check_redis = check_redis
        self._pinger = pinger
        self._clock = clock
        self._last_ok: float | None = None

    async def readiness(self) -> Readiness:
        db = await _probe(self._check_db)
        redis = None if self._check_redis is None else await _probe(self._check_redis)
        age = None if self._last_ok is None else self._clock() - self._last_ok
        telegram_ok = age is not None and age <= READY_MAX_AGE_SEC
        ok = db and telegram_ok and redis is not False
        return Readiness(ok=ok, db=db, telegram_age_sec=age, redis=redis)

    async def pulse(self) -> Readiness:
        try:
            await self._get_me()
            self._last_ok = self._clock()
        except Exception as exc:
            log.warning("pulse get_me failed: %s", type(exc).__name__)
        state = await self.readiness()
        if state.ok:
            await self._pinger.ping()
        else:
            await self._pinger.fail()
        return state

    async def run(self, stop: asyncio.Event) -> None:
        await self._pinger.start()
        while not stop.is_set():
            await self.pulse()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=PULSE_SEC)
