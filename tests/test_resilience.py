"""Telegram API chidamliligi: retry + circuit breaker (request middleware)."""

import asyncio

import pytest
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramEntityTooLarge,
    TelegramRetryAfter,
    TelegramServerError,
)

from vectorguard.config import settings
from vectorguard.core.telegram_resilience import (
    CircuitBreakerOpen,
    ResilientRequestMiddleware,
    _CircuitState,
)


class _Bot:
    def __init__(self, bot_id: int = 111) -> None:
        self.id = bot_id


class _Method:
    pass


# ── Circuit state mashinasi (birlik) ─────────────────────────────────────────

def test_circuit_opens_after_threshold():
    cb = _CircuitState(1, threshold=3, reset_timeout=30)
    assert cb.allow() is True
    cb.on_failure()
    cb.on_failure()
    assert cb.state == "closed"  # 2 < 3
    cb.on_failure()
    assert cb.state == "open" and cb.allow() is False  # 3 → ochildi


def test_circuit_success_resets_fails():
    cb = _CircuitState(1, threshold=3, reset_timeout=30)
    cb.on_failure()
    cb.on_failure()
    cb.on_success()
    assert cb.fails == 0 and cb.state == "closed"


def test_circuit_half_open_then_close(monkeypatch: pytest.MonkeyPatch):
    # Soxta soat: real sleep Windows'da (monotonic ~15ms aniqlik) flaky edi.
    clock = {"now": 1000.0}
    monkeypatch.setattr(
        "vectorguard.core.telegram_resilience.time.monotonic", lambda: clock["now"]
    )
    cb = _CircuitState(1, threshold=2, reset_timeout=0.05)
    cb.on_failure()
    cb.on_failure()
    assert cb.allow() is False  # ochiq, cooldown ichida
    clock["now"] += 0.06
    assert cb.allow() is True and cb.state == "half_open"  # cooldown tugadi
    cb.on_success()
    assert cb.state == "closed"


# ── Middleware: retry siyosati ───────────────────────────────────────────────

async def test_transient_retried_then_success(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tg_retry_base_delay", 0.0)  # sleep ~0
    mw = ResilientRequestMiddleware()
    n = {"c": 0}

    async def make_request(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        if n["c"] < 3:
            raise TelegramServerError(method=method, message="5xx")
        return "OK"

    r = await mw(make_request, _Bot(), _Method())
    assert r == "OK"
    assert n["c"] == 3  # 2 fail + 1 success


async def test_permanent_not_retried():
    mw = ResilientRequestMiddleware()
    n = {"c": 0}

    async def make_request(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        raise TelegramBadRequest(method=method, message="bad")

    with pytest.raises(TelegramBadRequest):
        await mw(make_request, _Bot(), _Method())
    assert n["c"] == 1  # doimiy xato — retry YO'Q


async def test_entity_too_large_not_retried():
    mw = ResilientRequestMiddleware()
    n = {"c": 0}

    async def make_request(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        raise TelegramEntityTooLarge(method=method, message="too big")

    with pytest.raises(TelegramEntityTooLarge):
        await mw(make_request, _Bot(), _Method())
    assert n["c"] == 1  # NetworkError subclass LEKIN doimiy — retry YO'Q


async def test_retry_after_respected(monkeypatch: pytest.MonkeyPatch):
    slept: list[float] = []

    async def fake_sleep(d: float) -> None:
        slept.append(d)

    monkeypatch.setattr("vectorguard.core.telegram_resilience.asyncio.sleep", fake_sleep)
    monkeypatch.setattr(settings, "tg_retry_after_cap", 3.0)
    mw = ResilientRequestMiddleware()
    n = {"c": 0}

    async def make_request(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        if n["c"] == 1:
            raise TelegramRetryAfter(method=method, message="flood", retry_after=2)
        return "OK"

    r = await mw(make_request, _Bot(), _Method())
    assert r == "OK"
    assert slept and abs(slept[0] - 2.1) < 0.01  # retry_after + 0.1 bufer


async def test_retry_after_over_cap_not_retried(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tg_retry_after_cap", 3.0)
    mw = ResilientRequestMiddleware()
    n = {"c": 0}

    async def make_request(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        raise TelegramRetryAfter(method=method, message="flood", retry_after=100)

    with pytest.raises(TelegramRetryAfter):
        await mw(make_request, _Bot(), _Method())
    assert n["c"] == 1  # cap oshdi — kutmaymiz, qayta urmaymiz


# ── Middleware: circuit breaker integratsiyasi ───────────────────────────────

async def test_circuit_opens_and_fast_fails(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tg_retry_max_attempts", 0)  # retry yo'q → har call 1 fail
    monkeypatch.setattr(settings, "cb_fail_threshold", 3)
    mw = ResilientRequestMiddleware()
    bot = _Bot(222)
    n = {"c": 0}

    async def failing(bot, method):  # type: ignore[no-untyped-def]
        n["c"] += 1
        raise TelegramServerError(method=method, message="5xx")

    for _ in range(3):
        with pytest.raises(TelegramServerError):
            await mw(failing, bot, _Method())
    assert n["c"] == 3
    # 4-chi: circuit ochiq → CircuitBreakerOpen, make_request CHAQIRILMAYDI
    with pytest.raises(CircuitBreakerOpen):
        await mw(failing, bot, _Method())
    assert n["c"] == 3  # tez fail — make_request qo'shimcha chaqirilmadi


async def test_circuit_recovers_via_half_open(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tg_retry_max_attempts", 0)
    monkeypatch.setattr(settings, "cb_fail_threshold", 2)
    monkeypatch.setattr(settings, "cb_reset_timeout", 0.05)
    mw = ResilientRequestMiddleware()
    bot = _Bot(333)

    async def failing(bot, method):  # type: ignore[no-untyped-def]
        raise TelegramServerError(method=method, message="5xx")

    async def ok(bot, method):  # type: ignore[no-untyped-def]
        return "OK"

    for _ in range(2):
        with pytest.raises(TelegramServerError):
            await mw(failing, bot, _Method())
    with pytest.raises(CircuitBreakerOpen):
        await mw(ok, bot, _Method())  # ochiq — ok bo'lsa ham yubormaydi
    await asyncio.sleep(0.06)  # cooldown
    r = await mw(ok, bot, _Method())  # half-open → success → closed
    assert r == "OK"
    assert mw.breaker(333).state == "closed"


async def test_permanent_error_does_not_open_circuit(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tg_retry_max_attempts", 0)
    monkeypatch.setattr(settings, "cb_fail_threshold", 2)
    mw = ResilientRequestMiddleware()
    bot = _Bot(444)

    async def bad(bot, method):  # type: ignore[no-untyped-def]
        raise TelegramBadRequest(method=method, message="bad")

    for _ in range(5):  # ko'p doimiy xato — circuit OCHILMASLIGI kerak
        with pytest.raises(TelegramBadRequest):
            await mw(bad, bot, _Method())
    assert mw.breaker(444).state == "closed"  # doimiy xato circuit hisobiga emas
