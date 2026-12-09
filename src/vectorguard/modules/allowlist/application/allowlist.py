"""Kanal oq ro'yxati — oq ro'yxatdagi kanalning post/forwardlari antiad/link/lock filtridan OZOD.

origin_channel_id() xabar qaysi kanaldan kelganini (kanal nomidan post YOKI forward) aniqlaydi.
Kesh va DB so'rovi: shared/infrastructure/allowlist.py.
"""

from __future__ import annotations

from typing import Any

from aiogram.types import Chat, Message


def origin_channel_id(msg: Message) -> int | None:
    """Xabar qaysi kanal nomidan/forward'idan kelganini qaytaradi (yo'q bo'lsa None).

    (1) sender_chat — "kanal nomidan yozish" (anonim admin bo'lsa sender_chat==chat, uni EMAS);
    (2) forward_from_chat / forward_origin.chat — kanaldan forward qilingan xabar.
    """
    sc: Chat | None = getattr(msg, "sender_chat", None)
    if sc is not None and sc.id != msg.chat.id:
        return sc.id
    ffc: Chat | None = getattr(msg, "forward_from_chat", None)
    if ffc is not None:
        return ffc.id
    fo: Any = getattr(msg, "forward_origin", None)
    ch: Chat | None = getattr(fo, "chat", None) if fo is not None else None
    if ch is not None:
        return ch.id
    return None
