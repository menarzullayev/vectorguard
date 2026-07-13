"""Business Bot handlerlari — `.ad` on-behalf reklama (Telegram Business Connection).

Oqim: ega botni Sozlamalar → Business → Chatbots orqali ulaydi (business_connection
update → BizConnection saqlaymiz). Keyin istalgan shaxsiy chatda `.ad` yozsa →
business_message update keladi → xabarni o'chirib, reklamani EGA nomidan yuboramiz.

Xavfsizlik: FAQAT ulanish EGASI va u ROOT_ADMINS ichida bo'lsa ishlaydi — begona
odam ommaviy botni ulab reklamamizni o'z nomidan spam qila olmasin.
"""

from __future__ import annotations

import contextlib
import logging

from aiogram import Bot, Router
from aiogram.types import BusinessConnection, Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.adpost import send_ad
from vectorguard.config import settings
from vectorguard.db.models import BizConnection

log = logging.getLogger(__name__)
router = Router(name="business")

# `.ad` va sinonimlari (aniq moslik — tasodifiy matnни ushlamasin)
_TRIGGERS = {".ad", ".reklama"}


@router.business_connection()
async def on_business_connection(
    business_connection: BusinessConnection, session: AsyncSession
) -> None:
    """Bot ulanganda/o'zgarganda ulanishni (id → ega + huquqlar) saqlaydi."""
    bc = business_connection
    rights = getattr(bc, "rights", None)
    # Bot API 9.0+ rights obyekti; eski can_reply fallback (bizga can_delete_all kerak)
    can_delete = bool(getattr(rights, "can_delete_all_messages", False)) if rights else False
    owner_id = bc.user.id if bc.user else 0

    row = await session.get(BizConnection, bc.id)
    if row is None:
        session.add(BizConnection(
            id=bc.id, user_id=owner_id, can_delete=can_delete,
            is_enabled=bool(bc.is_enabled),
        ))
    else:
        row.user_id = owner_id or row.user_id
        row.can_delete = can_delete
        row.is_enabled = bool(bc.is_enabled)
    await session.commit()
    log.info(
        "business_connection id=%s owner=%s enabled=%s can_delete=%s",
        bc.id, owner_id, bc.is_enabled, can_delete,
    )


@router.business_message()
async def on_business_message(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """`.ad` (ega yozgan) → o'chir + reklamani ega nomidan yubor."""
    # DIAGNOSTIKA (vaqtinchalik) — har business_message keldimi tekshiramiz
    log.info(
        "business_message RECV bcid=%s from=%s text=%r chat=%s",
        msg.business_connection_id,
        (msg.from_user.id if msg.from_user else None),
        (msg.text or "")[:20],
        (msg.chat.id if msg.chat else None),
    )
    text = (msg.text or "").strip().lower()
    if text not in _TRIGGERS:
        return  # boshqa xabarlarga tegmaymiz
    bcid = msg.business_connection_id
    if not bcid or msg.from_user is None:
        return
    conn = await session.get(BizConnection, bcid)
    # Faqat ega + ROOT (begona ulanish suiiste'molini oldini oladi)
    if (
        conn is None
        or msg.from_user.id != conn.user_id
        or conn.user_id not in settings.root_admins
    ):
        return
    # `.ad` triggerini o'chiramiz (ega yozgani uchun can_delete_all_messages kerak)
    if conn.can_delete:
        with contextlib.suppress(Exception):
            await bot.delete_business_messages(
                business_connection_id=bcid, message_ids=[msg.message_id]
            )
    # Reklamani ega nomidan o'sha chatga yuboramiz
    try:
        await send_ad(bot, msg.chat.id, bcid)
        log.info("ad sent on behalf owner=%s chat=%s", msg.from_user.id, msg.chat.id)
    except Exception:
        log.exception("ad send failed owner=%s chat=%s", msg.from_user.id, msg.chat.id)
