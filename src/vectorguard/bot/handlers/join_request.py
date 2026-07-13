import logging
import urllib.parse

from aiogram import Bot, Router
from aiogram.types import ChatJoinRequest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.core.metrics import join_requests_total
from vectorguard.db.models import Group
from vectorguard.services.antiraid import antiraid
from vectorguard.services.federation import enforce_check
from vectorguard.services.verification import (
    decline_join,
    new_nonce,
    store_join_request,
    upsert_group,
)

_CAPTCHA_MODES = ("slider", "button", "math")

log = logging.getLogger(__name__)
router = Router(name="join_request")


@router.chat_join_request()
async def handle_join_request(event: ChatJoinRequest, bot: Bot, session: AsyncSession) -> None:
    query_id = event.query_id
    bot_id = bot.id

    if not query_id:
        # query_id yo'q = foydalanuvchi guard bot flow'isiz (to'g'ridan) kirmoqchi.
        # WebApp slider ko'rsatib bo'lmaydi → RAD ETAMIZ (aks holda Telegram default
        # qabul qiladi va captchasiz kirib qoladi). qabulchi_uz_bot ham shunday qiladi.
        log.info("No query_id → decline user=%s group=%s", event.from_user.id, event.chat.id)
        await decline_join(bot_id, event.chat.id, event.from_user.id)
        join_requests_total.labels(result="declined").inc()
        return

    # Antiraid faol bo'lsa — yangi so'rovlarni avtomatik rad etamiz (raid to'lqinini to'xtatish).
    if antiraid.is_active(event.chat.id):
        await decline_join(bot_id, event.chat.id, event.from_user.id)
        join_requests_total.labels(result="declined").inc()
        log.info("antiraid active → decline user=%s group=%s", event.from_user.id, event.chat.id)
        return

    # Federatsiya bani (fban) — chat fed'i yoki obunalarida banlangan bo'lsa rad etamiz. W6.
    banned = await enforce_check(session, event.chat.id, event.from_user.id)
    if banned is not None:
        await decline_join(bot_id, event.chat.id, event.from_user.id)
        join_requests_total.labels(result="declined").inc()
        log.info("fedban decline user=%s fed=%s", event.from_user.id, banned[0])
        return

    user = event.from_user
    full_name = f"{user.first_name} {user.last_name or ''}".strip()
    nonce = new_nonce()

    try:
        await upsert_group(session, chat_id=event.chat.id, title=event.chat.title or "")
        await store_join_request(
            session,
            group_id=event.chat.id,
            bot_id=bot_id,
            user_id=user.id,
            username=user.username,
            full_name=full_name,
            query_id=query_id,
            nonce=nonce,
        )
        await session.commit()
    except IntegrityError:
        # Telegram bir xil update'ni qayta yubordi (retry) — query_id/nonce unique
        # cheklovga urildi. Birinchi urinishda slider allaqachon yuborilgan → toza chiqamiz.
        await session.rollback()
        log.info("duplicate join_request (Telegram retry) query_id=%s user=%s", query_id, user.id)
        return

    # Per-guruh captcha turi + auto-antiraid aniqlash
    grp = await session.get(Group, event.chat.id)
    mode = (grp.captcha_mode if grp and grp.captcha_mode else "slider")
    if mode not in _CAPTCHA_MODES:
        mode = "slider"
    # Raid aniqlash: auto yoqilgan bo'lsa va oynada juda ko'p join bo'lsa → antiraid'ni yoqamiz
    raid = antiraid.record_join(event.chat.id)
    if raid and grp and grp.antiraid_auto:
        antiraid.activate(event.chat.id)
        log.warning("AUTO antiraid activated group=%s", event.chat.id)

    # WebApp URL: chat_id + bot_id + nonce + verify endpoint + captcha mode
    # gn (guruh nomi) + to (timeout daqiqa) — WebApp UX konteksti (avatar/nom/countdown).
    webapp_url = (
        settings.webapp_url
        + "?"
        + urllib.parse.urlencode(
            {
                "cid": event.chat.id,
                "bid": bot_id,
                "n": nonce,
                "verify_url": settings.verify_url,
                "mode": mode,
                "gn": event.chat.title or "",
                "to": settings.verify_timeout_min,
            }
        )
    )

    join_requests_total.labels(result="pending").inc()

    # aiogram native shortcut — query_id avtomatik ishlatiladi
    try:
        await event.send_webapp(web_app_url=webapp_url)
    except Exception:
        log.exception("send_webapp failed for user=%s bot=%s", user.id, bot_id)
