"""Redis-ready abstraksiya: rate-limit va KV-cache.

Default — in-memory (hech narsa o'rnatish shart emas). REDIS_URL sozlansa —
Redis (bir necha instance orasida umumiy, restart-safe). App kodi o'zgarmaydi.
"""

from __future__ import annotations

import time
from typing import Any, Protocol, cast

from vectorguard.config import settings

# ── Rate limiter interfeysi ───────────────────────────────────────────────────


class RateLimiter(Protocol):
    async def hit(
        self, key: str, max_hits: int | None = None, window_sec: int | None = None
    ) -> bool:
        """True — ruxsat (limit ichida), False — limit oshdi.

        max_hits/window_sec berilsa — per-call override (per-guruh antiflood, W4).
        """
        ...


class InMemoryRateLimiter:
    """Bitta process uchun — sliding window (dict). Restart'da tozalanadi."""

    def __init__(self, max_hits: int, window_sec: int) -> None:
        self._max = max_hits
        self._window = window_sec
        self._hits: dict[str, list[float]] = {}
        self._calls = 0

    def _sweep(self, now: float) -> None:
        # Yozishni to'xtatgan foydalanuvchi kaliti abadiy qolmasin (memory leak).
        # Oynadan ancha eski (yoki bo'sh) bucketlarni tashlaymiz.
        cutoff = now - max(self._window * 10, 600)
        stale = [k for k, b in self._hits.items() if not b or b[-1] <= cutoff]
        for k in stale:
            self._hits.pop(k, None)

    async def hit(
        self, key: str, max_hits: int | None = None, window_sec: int | None = None
    ) -> bool:
        limit = max_hits if max_hits is not None else self._max
        window = window_sec if window_sec is not None else self._window
        now = time.monotonic()
        self._calls += 1
        if self._calls % 1000 == 0:
            self._sweep(now)
        bucket = self._hits.setdefault(key, [])
        cutoff = now - window
        bucket[:] = [t for t in bucket if t > cutoff]
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


class RedisRateLimiter:
    """Redis INCR+EXPIRE — ko'p instance orasida umumiy, restart-safe."""

    def __init__(self, redis: Any, max_hits: int, window_sec: int) -> None:
        self._redis = redis
        self._max = max_hits
        self._window = window_sec

    async def hit(
        self, key: str, max_hits: int | None = None, window_sec: int | None = None
    ) -> bool:
        limit = max_hits if max_hits is not None else self._max
        window = window_sec if window_sec is not None else self._window
        rkey = f"rl:{key}"
        n = await self._redis.incr(rkey)
        if n == 1:
            await self._redis.expire(rkey, window)
        return int(n) <= limit


# ── KV cache interfeysi (kelajak — welcome/sozlama keshi) ────────────────────


class KVCache(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl: int | None = None) -> None: ...


class InMemoryKV:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}

    async def get(self, key: str) -> str | None:
        item = self._data.get(key)
        if item is None:
            return None
        value, expires = item
        if expires is not None and time.monotonic() > expires:
            self._data.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        expires = time.monotonic() + ttl if ttl else None
        self._data[key] = (value, expires)


# ── Factory ───────────────────────────────────────────────────────────────────

_redis_client: Any = None


def _get_redis() -> Any:
    global _redis_client
    if _redis_client is None:
        import redis.asyncio as aioredis  # lazy — faqat REDIS_URL bo'lganda

        _redis_client = cast(Any, aioredis).from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def create_rate_limiter() -> RateLimiter:
    if settings.redis_url:
        return RedisRateLimiter(
            _get_redis(), settings.rate_limit_max, settings.rate_limit_window_sec
        )
    return InMemoryRateLimiter(settings.rate_limit_max, settings.rate_limit_window_sec)


def create_flood_limiter() -> RateLimiter:
    """Anti-flood uchun alohida limiter (boshqa oyna/chegara). hit()==False → flood."""
    if settings.redis_url:
        return RedisRateLimiter(
            _get_redis(), settings.flood_max_messages, settings.flood_window_sec
        )
    return InMemoryRateLimiter(settings.flood_max_messages, settings.flood_window_sec)


async def close_cache() -> None:
    """Lifespan shutdown — Redis ulanishini yopadi."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


# Global rate limiter (in-memory default, REDIS_URL bo'lsa Redis)
rate_limiter: RateLimiter = create_rate_limiter()

# Global flood limiter (anti-flood — xabar toshqini)
flood_limiter: RateLimiter = create_flood_limiter()
