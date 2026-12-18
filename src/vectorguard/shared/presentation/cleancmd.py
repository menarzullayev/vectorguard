"""Clean Commands — /buyruq xabarlarini qayta ishlangach avto-o'chirish (guruh tozaligi).

Group.clean_commands yoqilgan bo'lsa: outer middleware handler tugagach guruhdagi
buyruq xabarini (best-effort) o'chiradi. Per-tur (admin/user/other) mask bilan cheklanadi.
Sozlama TTL-cache bilan (DB'ni har xabarda urmaymiz).
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.domain.clean import COMMAND_BITS, should_clean
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group

_GROUP = ("group", "supergroup")


class CleanCommandCache:
    """Group.clean_commands + per-tur mask — TTL kesh (chat_id → (enabled, mask))."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[tuple[bool, int], float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> tuple[bool, int]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        row = (
            await session.execute(
                select(Group.clean_commands, Group.clean_command_mask).where(Group.id == chat_id)
            )
        ).first()
        val: tuple[bool, int] = (bool(row[0]), int(row[1])) if row else (False, 0)
        self._cache[chat_id] = (val, now + self._ttl)
        return val

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


clean_cmd_cache = CleanCommandCache()


async def _should_clean_cmd(bot: Any, event: Message, session: AsyncSession, mask: int) -> bool:
    """mask==0 → hammasi; aks holda yuboruvchi kategoriyasi (admin/user/other) bo'yicha."""
    if mask == 0:
        return True
    if event.sender_chat is not None:
        bit = COMMAND_BITS["other"]
    elif event.from_user is not None and await admin_cache.is_admin(
        bot, event.chat.id, event.from_user.id
    ):
        bit = COMMAND_BITS["admin"]
    else:
        bit = COMMAND_BITS["user"]
    return should_clean(mask, bit)


class CleanCommandMiddleware(BaseMiddleware):
    """Handler tugagach — guruh buyruq xabarini o'chiradi (clean_commands yoqilgan bo'lsa)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        result = await handler(event, data)
        if isinstance(event, Message) and event.chat.type in _GROUP:
            text = event.text or event.caption
            session = data.get("session")
            bot = data.get("bot")
            if (
                text
                and text.lstrip().startswith("/")
                and session is not None
                and bot is not None
                and await _addressed_to_us(bot, text)
            ):
                enabled, mask = await clean_cmd_cache.get(session, event.chat.id)
                if enabled and await _should_clean_cmd(bot, event, session, mask):
                    with contextlib.suppress(Exception):
                        await bot.delete_message(event.chat.id, event.message_id)
        return result


async def _addressed_to_us(bot: Any, text: str) -> bool:
    """`/cmd` (bare) yoki `/cmd@bizning_username` bo'lsa True. Boshqa botga (`/cmd@other`)
    qaratilgan buyruqlarni O'CHIRMAYMIZ — ular begona botning ishi."""
    token = text.lstrip().split(maxsplit=1)[0]  # birinchi so'z, masalan "/ban@otherbot"
    if "@" not in token:
        return True  # bare /cmd — o'zimizniki deb hisoblaymiz
    mention = token.split("@", 1)[1].lower()
    with contextlib.suppress(Exception):
        me = await bot.me()
        if me.username and mention == me.username.lower():
            return True
    return False
