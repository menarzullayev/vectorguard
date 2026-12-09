"""Telegram API chidamliligi: retry (transient xatolar) + circuit breaker.

aiogram request middleware — HAR API chaqiruvini (approve/decline/restrict/kick/send/
webhook) o'raydi. Transient xatolarni (RetryAfter/NetworkError/ServerError) backoff
bilan qayta uradi; doimiy xatolarni (BadRequest/Forbidden/Unauthorized/...) darhol
uzatadi (caller hal qiladi). Circuit breaker — bot ketma-ket ko'p transient xato bersa
(Telegram down/flood), circuit "ochiladi" va cooldown davomida chaqiruvlar tez fail
qiladi (Telegram'ni bo'shatadi), keyin half-open bilan bitta sinov qiladi.

Per-bot, IN-MEMORY: circuit har processning O'Z ulanishini himoya qiladi — ko'p worker
bo'lsa har biri mustaqil (Redis kerak emas; rate-limit'dan farqli — bu process-local).
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from aiogram.client.session.middlewares.base import (
    BaseRequestMiddleware,
    NextRequestMiddlewareType,
)
from aiogram.exceptions import (
    TelegramEntityTooLarge,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.methods.base import TelegramMethod, TelegramType

from vectorguard.config import settings
from vectorguard.shared.infrastructure.core.metrics import circuit_opens_total, tg_retries_total

if TYPE_CHECKING:
    from aiogram import Bot
    from aiogram.methods.base import Response

log = logging.getLogger(__name__)

# Transient — qayta urishga arziydi. RetryAfter (flood), NetworkError (ulanish/timeout),
# ServerError (5xx). RestartingTelegram → ServerError; shu tur ostida.
_RETRYABLE = (TelegramRetryAfter, TelegramNetworkError, TelegramServerError)


class CircuitBreakerOpen(TelegramServerError):
    """Circuit ochiq — chaqiruv Telegram'ga umuman yuborilmasdan tez fail qildi.

    TelegramServerError (→ TelegramAPIError) subclass'i: mavjud handlerlar (verify/
    verification.py) uni boshqa Telegram xatolari kabi tutadi va graceful degrade qiladi.
    """

    def __init__(self, method: TelegramMethod[TelegramType], bot_id: int) -> None:
        super().__init__(method=method, message=f"circuit breaker open for bot {bot_id}")
        self.bot_id = bot_id


class _CircuitState:
    """Bitta bot uchun circuit breaker holat mashinasi (closed/open/half_open)."""

    def __init__(self, bot_id: int, threshold: int, reset_timeout: float) -> None:
        self.bot_id = bot_id
        self._threshold = threshold
        self._reset_timeout = reset_timeout
        self.state = "closed"  # closed | open | half_open
        self.fails = 0
        self._opened_at = 0.0

    def allow(self) -> bool:
        """False → circuit ochiq, chaqiruvni yubormaymiz (tez fail)."""
        if self.state == "open":
            if time.monotonic() - self._opened_at >= self._reset_timeout:
                self.state = "half_open"  # cooldown tugadi — bitta sinovga ruxsat
                log.warning("circuit half-open bot=%s (tiklanish sinovi)", self.bot_id)
                return True
            return False
        return True  # closed yoki half_open

    def on_success(self) -> None:
        if self.state != "closed":
            log.info("circuit closed bot=%s (tiklandi)", self.bot_id)
        self.state = "closed"
        self.fails = 0

    def on_failure(self) -> None:
        if self.state == "half_open":
            self._open()  # sinov muvaffaqiyatsiz → yana ochamiz
            return
        self.fails += 1
        if self.fails >= self._threshold:
            self._open()

    def _open(self) -> None:
        if self.state != "open":
            log.warning(
                "circuit OCHILDI bot=%s (%d ketma-ket xato) — %.0fs cooldown",
                self.bot_id,
                self.fails,
                self._reset_timeout,
            )
            circuit_opens_total.labels(bot_id=str(self.bot_id)).inc()
        self.state = "open"
        self._opened_at = time.monotonic()


class ResilientRequestMiddleware(BaseRequestMiddleware):
    """aiogram request middleware — retry + per-bot circuit breaker."""

    def __init__(self) -> None:
        self._breakers: dict[int, _CircuitState] = {}

    def breaker(self, bot_id: int) -> _CircuitState:
        cb = self._breakers.get(bot_id)
        if cb is None:
            cb = _CircuitState(bot_id, settings.cb_fail_threshold, settings.cb_reset_timeout)
            self._breakers[bot_id] = cb
        return cb

    def _delay(self, exc: Exception, attempt: int) -> float | None:
        """Keyingi urinishgacha kutish (soniya). None → kutmaymiz (qayta urmaymiz)."""
        if isinstance(exc, TelegramRetryAfter):
            if exc.retry_after > settings.tg_retry_after_cap:
                return None  # Telegram juda uzoq kutishni so'radi — latency uchun tashlaymiz
            return float(exc.retry_after) + 0.1
        # Network/Server — eksponensial backoff (0.3 → 0.6 → 1.2 ...)
        return float(settings.tg_retry_base_delay * (2 ** (attempt - 1)))

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        cb = self.breaker(bot.id)
        if not cb.allow():
            raise CircuitBreakerOpen(method, bot.id)

        attempt = 0
        while True:
            try:
                response = await make_request(bot, method)
            except TelegramEntityTooLarge:
                # NetworkError subclass'i LEKIN doimiy (fayl katta) — qayta urmaymiz,
                # circuit hisobiga emas.
                raise
            except _RETRYABLE as exc:
                attempt += 1
                delay = self._delay(exc, attempt)
                if attempt > settings.tg_retry_max_attempts or delay is None:
                    cb.on_failure()  # urinishlar tugadi → circuit hisobiga
                    raise
                tg_retries_total.labels(method=type(method).__name__).inc()
                log.warning(
                    "tg retry %d/%d %s (bot=%s) %.1fs: %s",
                    attempt,
                    settings.tg_retry_max_attempts,
                    type(method).__name__,
                    bot.id,
                    delay,
                    exc.__class__.__name__,
                )
                await asyncio.sleep(delay)
            except Exception:
                # Doimiy xato (BadRequest/Forbidden/Unauthorized/NotFound/Conflict) yoki
                # kutilmagan — circuit hisobiga EMAS, darhol uzatamiz.
                raise
            else:
                cb.on_success()
                return response


# Global singleton — barcha botlar uchun (circuit holati bot_id bo'yicha ajratilgan)
resilient_middleware = ResilientRequestMiddleware()
