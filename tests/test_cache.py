"""Redis-ready abstraksiya: in-memory rate-limiter va KV-cache."""

from vectorguard.shared.infrastructure.core.cache import (
    InMemoryKV,
    InMemoryRateLimiter,
    create_rate_limiter,
)

# ── InMemoryRateLimiter ──────────────────────────────────────────────────────


async def test_limiter_allows_up_to_max():
    rl = InMemoryRateLimiter(max_hits=3, window_sec=60)
    assert [await rl.hit("u") for _ in range(3)] == [True, True, True]


async def test_limiter_blocks_over_max():
    rl = InMemoryRateLimiter(max_hits=3, window_sec=60)
    for _ in range(3):
        await rl.hit("u")
    assert await rl.hit("u") is False  # 4-urinish


async def test_limiter_keys_independent():
    rl = InMemoryRateLimiter(max_hits=1, window_sec=60)
    assert await rl.hit("a") is True
    assert await rl.hit("b") is True  # boshqa key alohida
    assert await rl.hit("a") is False  # a limiti tugadi


# ── InMemoryKV ────────────────────────────────────────────────────────────────


async def test_kv_set_get():
    kv = InMemoryKV()
    await kv.set("k", "v")
    assert await kv.get("k") == "v"


async def test_kv_missing_returns_none():
    kv = InMemoryKV()
    assert await kv.get("nope") is None


async def test_kv_ttl_expires():
    kv = InMemoryKV()
    await kv.set("k", "v", ttl=0)  # darhol eskiradi (monotonic > expires)
    # ttl=0 → expires = now+0 = now; keyingi get'da now > expires bo'lmasligi mumkin,
    # shuning uchun manfiy TTL bilan aniq eskirishni tekshiramiz
    await kv.set("k2", "v2", ttl=-1)
    assert await kv.get("k2") is None


# ── Factory ───────────────────────────────────────────────────────────────────


def test_factory_returns_inmemory_without_redis():
    # REDIS_URL bo'sh (test muhitida) → InMemory
    rl = create_rate_limiter()
    assert isinstance(rl, InMemoryRateLimiter)
