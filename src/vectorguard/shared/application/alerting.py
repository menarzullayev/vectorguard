"""Admin alertlari (audit G04/G06) — o'z-host, tashqi SaaS yo'q.

Jiddiy xatolar/health muammolari root adminga Telegram DM orqali yuboriladi.
Spam bo'lmasligi uchun dedup kaliti bo'yicha throttle (default 10 daqiqa) — bir xil
muammo oynada bir marta xabar beradi.
"""

from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)

_last_sent: dict[str, float] = {}
_THROTTLE_SEC = 600.0


async def alert_admin(
    text: str, dedup_key: str | None = None, throttle: float = _THROTTLE_SEC
) -> bool:
    """Root adminga ogohlantirish DM. Throttled; xato bo'lsa chaqiruvchini yiqitmaydi.

    True = yuborildi; False = throttled yoki admin/bot yo'q yoki yuborish imkonsiz.
    """
    from vectorguard.config import settings
    from vectorguard.shared.infrastructure.core.registry import all_bots

    key = dedup_key or text
    now = time.monotonic()
    last = _last_sent.get(key)
    if last is not None and (now - last) < throttle:
        return False

    admins = sorted(settings.root_admins)
    bots = list(all_bots())
    if not admins or not bots:
        return False

    _last_sent[key] = now  # throttle'ni urinishdan oldin belgilaymiz (spam oldini)
    body = f"⚠️ VectorGuard\n{text}"[:4000]
    for bot in bots:
        try:
            await bot.send_message(admins[0], body)
            return True
        except Exception:
            log.debug("alert_admin send failed via bot=%s", getattr(bot, "id", "?"))
            continue
    return False
