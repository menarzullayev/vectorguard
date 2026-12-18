"""Tasdiqlangan a'zoga welcome xabari (fillings, media, clean_welcome, brending, member tag).

Presentation-independent: used by the API verify route and by the open-captcha bot handler.
"""

import asyncio
import contextlib
import logging
from typing import Any

from aiogram.exceptions import TelegramAPIError

from vectorguard.shared.application.fillings import apply_fillings, build_context, has_greeting
from vectorguard.shared.application.growth import branding_html
from vectorguard.shared.domain.emoji import ce
from vectorguard.shared.domain.growth import branding_enabled
from vectorguard.shared.infrastructure.core.registry import get_bot
from vectorguard.shared.infrastructure.db.models import Group

log = logging.getLogger(__name__)

# cleanwelcome: guruh → oxirgi welcome message_id (yangi kelganda eskisi o'chiriladi).
_last_welcome: dict[int, int] = {}
# Per-guruh lock — bir vaqtda kelgan join'lar (raid) welcome'ni orphan qilmasligi uchun.
_welcome_locks: dict[int, asyncio.Lock] = {}


def _welcome_lock(chat_id: int) -> asyncio.Lock:
    lock = _welcome_locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _welcome_locks[chat_id] = lock
    return lock


async def deliver_welcome(
    bot_id: int, chat_id: int, user: dict[str, Any], group: Group | None
) -> None:
    """Tasdiqlangan a'zoga welcome (fillings, media, clean_welcome, brending) + member tag."""
    if group and group.welcome_enabled and (group.welcome_message or group.welcome_media_id):
        raw = group.welcome_message or ""
        count = None
        if raw and ("{count}" in raw.lower() or "{membercount}" in raw.lower()):
            b = get_bot(bot_id)
            if b is not None:
                try:
                    count = await b.get_chat_member_count(chat_id)
                except Exception:
                    count = None
        ctx = build_context(
            first=user.get("first_name", ""),
            last=user.get("last_name"),
            username=user.get("username"),
            user_id=user["id"],
            chat_title=group.title or "",
            count=count,
        )
        caption = apply_fillings(raw, ctx) if raw else ""
        if not has_greeting(raw):  # salomlashuv fillingi yo'q → avtomatik prefiks
            prefix = f"{ce('party')} {ctx['mention']}"
            caption = f"{prefix}, {caption}" if caption else prefix
        if branding_enabled(group):  # G4-2 viral yozuv (Premium o'chira oladi)
            wb = get_bot(bot_id)
            with contextlib.suppress(Exception):
                me = await wb.me() if wb is not None else None
                if me is not None and me.username:
                    caption += branding_html(
                        group.language or user.get("language_code"),
                        me.username,
                        "welcome",
                    )

        media_id = group.welcome_media_id
        media_type = group.welcome_media_type

        async def _send() -> object | None:
            return await send_welcome(
                bot_id,
                chat_id,
                caption,
                media_id=media_id,
                media_type=media_type,
            )

        if group.clean_welcome:
            # Per-guruh lock ostida: yangini yubor+saqla, so'ng eskisini o'chir (race-safe).
            async with _welcome_lock(chat_id):
                prev = _last_welcome.get(chat_id)
                sent = await _send()
                mid = getattr(sent, "message_id", None)
                if mid is not None:
                    _last_welcome[chat_id] = mid
                if prev is not None:
                    bprev = get_bot(bot_id)
                    if bprev is not None:
                        with contextlib.suppress(Exception):
                            await bprev.delete_message(chat_id, prev)
        else:
            await _send()

    # 8b. B2 - tasdiqlangan a'zoga Member Tag (huquq/limit buzilsa jimgina o'tadi)
    if group and group.verified_tag:
        from vectorguard.shared.infrastructure.member_tags import tag_member

        await tag_member(bot_id, chat_id, user["id"], group.verified_tag)


async def send_welcome(
    bot_id: int,
    chat_id: int,
    text: str | None,
    media_id: str | None = None,
    media_type: str | None = None,
) -> object | None:
    """Welcome yuboradi — media bo'lsa caption bilan, aks holda matn. Xabarni qaytaradi."""
    bot = get_bot(bot_id)
    if bot is None:
        return None
    caption = text[:1024] if text else None  # media caption Telegram limiti
    try:
        if media_id and media_type == "photo":
            return await bot.send_photo(chat_id=chat_id, photo=media_id, caption=caption)
        if media_id and media_type == "video":
            return await bot.send_video(chat_id=chat_id, video=media_id, caption=caption)
        if media_id and media_type == "animation":
            return await bot.send_animation(chat_id=chat_id, animation=media_id, caption=caption)
        if text:
            return await bot.send_message(chat_id=chat_id, text=text)
    except TelegramAPIError as e:
        log.warning("send_welcome failed bot=%s chat=%s: %s", bot_id, chat_id, type(e).__name__)
    except Exception:
        log.exception("send_welcome failed bot=%s chat=%s", bot_id, chat_id)
    return None
