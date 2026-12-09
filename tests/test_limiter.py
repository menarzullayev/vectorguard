"""Outgoing send limiter (0008.82): per-chat spacing, no cross-chat blocking, bounded memory."""

import asyncio
import time

from vectorguard.shared.infrastructure.core.limiter import TelegramSendLimiter


async def test_limiter_spaces_sends_to_one_chat() -> None:
    limiter = TelegramSendLimiter(private_per_second=5, global_per_second=1000)
    start = time.monotonic()
    for _ in range(10):  # 5 fit the first second's budget, the next 5 wait for refill
        async with limiter.slot(42):
            pass
    assert time.monotonic() - start >= 0.8


async def test_limiter_does_not_block_other_chats() -> None:
    limiter = TelegramSendLimiter(private_per_second=1, global_per_second=1000)
    start = time.monotonic()

    async def send(chat_id: int) -> None:
        async with limiter.slot(chat_id):
            pass

    await asyncio.gather(*(send(chat_id) for chat_id in range(1, 51)))
    assert time.monotonic() - start < 0.5


async def test_limiter_memory_is_bounded() -> None:
    limiter = TelegramSendLimiter(global_per_second=10_000, max_chats=100)
    for chat_id in range(1, 301):
        async with limiter.slot(chat_id):
            pass
    assert limiter.tracked_chats == 100
