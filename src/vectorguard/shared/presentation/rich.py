"""Rich messages (Bot API 10.1+) — jadval, sarlavha, sana-vaqt; ephemeral bilan birga.

Rich yuborib bo'lmasa (eski klient/API xatosi) — oddiy HTML matnga qaytamiz, shuning
uchun har chaqiruv `fallback` matnini ham oladi.
"""

import html
import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from aiogram.types import EphemeralMessageParameters, InputRichMessage, Message, ReplyParameters

from vectorguard.shared.presentation.ephemeral import reply_private

log = logging.getLogger(__name__)

_GROUP = {"group", "supergroup"}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def tg_time(dt: datetime | None, fmt: str = "dt") -> str:
    """Foydalanuvchi vaqt mintaqasida ko'rinadigan sana-vaqt (date_time entity)."""
    if dt is None:
        return "—"
    stamp = esc(dt.strftime("%d.%m %H:%M"))
    return f'<tg-time unix="{int(dt.timestamp())}" format="{fmt}">{stamp}</tg-time>'


def table(headers: Sequence[str], rows: Sequence[Sequence[str]], caption: str = "") -> str:
    """Hujayralar TAYYOR HTML (chaqiruvchi esc() qiladi) — faqat inline formatlash mumkin."""
    cap = f"<caption>{caption}</caption>" if caption else ""
    head = "<tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr>"
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table bordered striped compact>{cap}{head}{body}</table>"


async def reply_rich(msg: Message, rich_html: str, fallback: str, *, private: bool = True) -> None:
    """Buyruqqa rich javob. Guruhda `private=True` → faqat buyruq egasiga (ephemeral)."""
    bot = msg.bot
    if bot is None:
        await msg.answer(fallback)
        return
    content = InputRichMessage(html=rich_html, skip_entity_detection=True)
    in_group = msg.chat.type in _GROUP and msg.from_user is not None
    # (reply, ephemeral) juftliklari — birinchi qabul qilingani ishlatiladi.
    attempts: list[tuple[ReplyParameters | None, EphemeralMessageParameters | None]] = []
    if msg.ephemeral_message_id:
        attempts.append((msg.as_reply_parameters(), msg.as_ephemeral_message_parameters()))
    elif in_group and private:
        # reason: from_user is Optional in the stubs
        eph = EphemeralMessageParameters(receiver_user_id=msg.from_user.id)  # type: ignore[union-attr]
        attempts.append((ReplyParameters(message_id=msg.message_id), eph))
        attempts.append((None, eph))
    else:
        attempts.append((ReplyParameters(message_id=msg.message_id), None))
    for reply, eph_params in attempts:
        kw: dict[str, Any] = {}
        if reply is not None:
            kw["reply_parameters"] = reply
        if eph_params is not None:
            kw["ephemeral_message_parameters"] = eph_params
        try:
            await bot.send_rich_message(chat_id=msg.chat.id, rich_message=content, **kw)
            return
        except Exception as e:
            log.debug("rich send rejected chat=%s: %s", msg.chat.id, e)
    if private:
        await reply_private(msg, fallback)
    else:
        await msg.reply(fallback)
