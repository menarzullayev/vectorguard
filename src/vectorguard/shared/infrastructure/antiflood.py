"""Anti-flood — xabar toshqiniga qarshi message OUTER middleware.

Har guruh xabarini kuzatadi; foydalanuvchi `flood_window_sec` ichida `flood_max_messages`
dan ko'p yozsa → vaqtinchalik mute (`flood_mute_min`). Adminlar mustasno (TTL kesh bilan).
Hisoblagich: `core/cache.flood_limiter` (in-memory yoki Redis). OUTER middleware — HAR
xabarda ishlaydi (handler mos kelmasa ham) va propagatsiyani BLOKLAMAYDI.
"""

from __future__ import annotations

import html
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import normalize_lang, t
from vectorguard.shared.infrastructure.core.cache import flood_limiter
from vectorguard.shared.infrastructure.core.metrics import flood_mutes_total
from vectorguard.shared.infrastructure.db.models import Group

log = logging.getLogger(__name__)

_GROUP_TYPES = ("group", "supergroup")


class FloodConfigCache:
    """Per-guruh antiflood sozlamalari (None → global settings). TTL kesh. W4."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[tuple[int, int, int, str], float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> tuple[int, int, int, str]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        grp = await session.get(Group, chat_id)
        cfg = (
            grp.flood_max if grp and grp.flood_max else settings.flood_max_messages,
            grp.flood_window if grp and grp.flood_window else settings.flood_window_sec,
            grp.flood_mute if grp and grp.flood_mute else settings.flood_mute_min,
            grp.flood_action if grp and grp.flood_action else settings.flood_action,
        )
        self._cache[chat_id] = (cfg, now + self._ttl)
        return cfg

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


flood_config = FloodConfigCache()


class AdminCache:
    """Guruh adminlari ID'lari — TTL kesh (flood'da API-per-message oldini oladi)."""

    def __init__(self, ttl: float = 300.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[set[int], float]] = {}

    async def is_admin(self, bot: Any, chat_id: int, user_id: int) -> bool:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return user_id in entry[0]
        try:
            admins = await bot.get_chat_administrators(chat_id)
            ids = {a.user.id for a in admins}
        except Exception:
            if entry is not None:
                return user_id in entry[0]  # eski keshni ishlatamiz
            return True  # noaniq → admin deb hisoblaymiz (false-mute oldini, fail-open)
        self._cache[chat_id] = (ids, now + self._ttl)
        return user_id in ids

    def invalidate(self, chat_id: int) -> None:
        """Keshni majburan tozalaydi (/admincache — qo'lda promote/demote'dan keyin)."""
        self._cache.pop(chat_id, None)


admin_cache = AdminCache()


class AntiFloodMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if settings.flood_enabled and _is_group_user_msg(event):
            # reason: middleware data is a dict of Any
            await self._check(event, data["bot"], data.get("session"))  # type: ignore[arg-type]
        return await handler(event, data)

    async def _check(self, event: Message, bot: Any, session: AsyncSession | None) -> None:
        chat_id = event.chat.id
        user = event.from_user
        if user is None:
            return
        # FAIL-OPEN: DB o'qish xato bersa ham OUTER middleware xabar propagatsiyasini
        # bloklamasligi kerak — global default'ga qaytamiz (xabar yo'qolib ketmasin).
        try:
            if session is None:
                raise RuntimeError("no session")
            fmax, fwin, fmute, faction = await flood_config.get(session, chat_id)
        except Exception:
            fmax, fwin = settings.flood_max_messages, settings.flood_window_sec
            fmute, faction = settings.flood_mute_min, settings.flood_action
        try:
            within_limit = await flood_limiter.hit(f"flood:{chat_id}:{user.id}", fmax, fwin)
        except Exception:
            # Limiter (Redis) uzilishi → flood emas deb hisoblaymiz. FAIL-OPEN:
            # OUTER middleware hech qachon xabar propagatsiyasini bloklamasligi kerak.
            log.debug("flood_limiter unavailable — skip (fail-open)")
            return
        if within_limit:
            return  # limit ichida — flood emas
        if await admin_cache.is_admin(bot, chat_id, user.id):
            return  # adminni mute qilmaymiz
        from vectorguard.shared.infrastructure.member_actions import (
            ban_member,
            kick_member,
            restrict_member,
        )

        until = datetime.now(UTC) + timedelta(minutes=fmute)
        if faction == "ban":
            ok = await ban_member(bot.id, chat_id, user.id, until_date=until)
        elif faction == "kick":
            ok = await kick_member(bot.id, chat_id, user.id)
        else:  # mute
            ok = await restrict_member(bot.id, chat_id, user.id, can_send=False, until_date=until)
        if not ok:
            return
        flood_mutes_total.inc()
        log.info("flood %s chat=%s user=%s %dmin", faction, chat_id, user.id, fmute)
        await _record_flood(chat_id, user.id, faction, f"flood:{fmax}/{fwin}s {fmute}min")
        if settings.flood_notify:
            lang = normalize_lang(user.language_code)
            name = html.escape(user.first_name or "")  # HTML-parse (parse_mode=HTML)
            mention = f'<a href="tg://user?id={user.id}">{name}</a>'
            try:
                await bot.send_message(chat_id, t("flood_muted", lang, user=mention, min=fmute))
            except Exception:
                log.debug("flood notify failed chat=%s", chat_id)


async def _record_flood(chat_id: int, user_id: int, action: str, reason: str) -> None:
    """Flood harakatini mod_logs'ga yozadi. FAIL-OPEN: DB xatosi xabar oqimini to'xtatmaydi."""
    try:
        from vectorguard.shared.infrastructure.db import async_session_factory
        from vectorguard.shared.infrastructure.db.models import ModLog

        async with async_session_factory() as s:
            s.add(
                ModLog(
                    group_id=chat_id,
                    actor_id=0,
                    target_id=user_id,
                    action=f"flood_{action}",
                    reason=reason,
                )
            )
            await s.commit()
    except Exception:
        log.warning("flood modlog write failed chat=%s", chat_id, exc_info=True)


def _is_group_user_msg(event: TelegramObject) -> bool:
    return (
        isinstance(event, Message)
        and event.chat.type in _GROUP_TYPES
        and event.from_user is not None
        and not event.from_user.is_bot
    )
