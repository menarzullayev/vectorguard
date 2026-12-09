"""Update → faollik turi (shared.application.activity). OUTER middleware, FAIL-OPEN."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update, User

from vectorguard.shared.domain.activity import REACH_KIND
from vectorguard.shared.infrastructure import activity

log = logging.getLogger(__name__)

_GROUP = {"group", "supergroup"}


def classify(update: Update) -> tuple[User, str, int] | None:
    """(foydalanuvchi, tur, group_id) yoki None (hisobga olinmaydi)."""
    if (m := update.message) is not None and m.from_user is not None:
        if m.chat.type == "private":
            return m.from_user, "private", 0
        if m.chat.type in _GROUP:
            ents = list(m.entities or [])
            is_cmd = any(e.type == "bot_command" and e.offset == 0 for e in ents)
            return m.from_user, "command" if is_cmd else REACH_KIND, m.chat.id
        return None
    if (c := update.callback_query) is not None:
        chat = getattr(c.message, "chat", None)
        gid = chat.id if chat is not None and chat.type in _GROUP else 0
        return c.from_user, "button", gid
    if (j := update.chat_join_request) is not None:
        return j.from_user, "join", j.chat.id
    if (q := update.inline_query) is not None:
        return q.from_user, "inline", 0
    if (gm := update.guest_message) is not None and gm.from_user is not None:
        return gm.from_user, "guest", 0
    if (mc := update.my_chat_member) is not None and mc.chat.type in _GROUP:
        return mc.from_user, "setup", mc.chat.id
    return None


class ActivityMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Update):
            try:
                hit = classify(event)
                if hit is not None and not hit[0].is_bot:
                    await activity.record(hit[0].id, hit[1], hit[2])
            except Exception:
                log.debug("activity record failed", exc_info=True)
        return await handler(event, data)
