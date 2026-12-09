"""B2 — Telegram setChatMemberTag (Bot API 9.5). Huquq/limit buzilsa jimgina False.

Bot admin + `can_manage_tags` huquqini talab qiladi. Teg qoidasi: application/member_tags.py.
"""

from __future__ import annotations

import logging

from vectorguard.shared.infrastructure.core.registry import get_bot

log = logging.getLogger(__name__)


async def tag_member(bot_id: int, chat_id: int, user_id: int, tag: str) -> bool:
    """A'zoga teg o'rnatadi. Huquq yo'q / xato bo'lsa False (jimgina)."""
    bot = get_bot(bot_id)
    if bot is None or not tag:
        return False
    try:
        await bot.set_chat_member_tag(chat_id=chat_id, user_id=user_id, tag=tag)
        return True
    except Exception as e:  # CHAT_ADMIN_REQUIRED, user is admin, limit, ...
        log.warning("tag_member failed chat=%s user=%s: %s", chat_id, user_id, type(e).__name__)
        return False
