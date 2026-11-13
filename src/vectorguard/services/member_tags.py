"""B2 — tasdiqlangan a'zolarga Telegram Member Tag (setChatMemberTag, Bot API 9.5).

Bot admin + `can_manage_tags` huquqini talab qiladi. Teg: 0-16 belgi, emoji yo'q,
faqat oddiy a'zolar (admin emas). Huquq/limit buzilsa jimgina o'tkazib yuboriladi
(moderatsiya oqimini buzmaslik uchun).
"""

from __future__ import annotations

import logging
import unicodedata

from vectorguard.core.registry import get_bot

log = logging.getLogger(__name__)

TAG_MAX = 16


def sanitize_tag(raw: str) -> str:
    """Tegni Telegram talabiga moslaydi.

    Harf (L*), raqam (N*), tinish (P*) va bo'sh joy saqlanadi; emoji/belgi (S*),
    boshqaruv (C*) va diakritik bo'lmagan belgilar olib tashlanadi; 16 belgigacha
    qisqartiriladi. Bo'sh qaytsa — yaroqsiz (chaqiruvchi rad etadi).
    """
    out: list[str] = []
    for ch in (raw or "").strip():
        if ch == " " or unicodedata.category(ch)[0] in ("L", "N", "P"):
            out.append(ch)
    return "".join(out).strip()[:TAG_MAX]


async def tag_member(bot_id: int, chat_id: int, user_id: int, tag: str) -> bool:
    """A'zoga teg o'rnatadi. Huquq yo'q / xato bo'lsa False (jimgina)."""
    bot = get_bot(bot_id)
    if bot is None or not tag:
        return False
    try:
        await bot.set_chat_member_tag(chat_id=chat_id, user_id=user_id, tag=tag)
        return True
    except Exception as e:  # CHAT_ADMIN_REQUIRED, user is admin, limit, ...
        log.warning(
            "tag_member failed chat=%s user=%s: %s", chat_id, user_id, type(e).__name__
        )
        return False
