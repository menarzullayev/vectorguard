"""White-label klon provisioning — managed bot → VectorGuard kodini yuritadi.

Klon bot registry'ga qo'shiladi; uning webhook'i /webhook/{clone_id} ga keladi va
ayni VectorGuard dispatcher'i (multi-bot) qayta ishlaydi. Tokenlar clone_bots jadvalida
saqlanadi → restart'da load_clones qayta ro'yxatga oladi.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.shared.infrastructure.core import registry
from vectorguard.shared.infrastructure.core.crypto import decrypt_secret, encrypt_secret
from vectorguard.shared.infrastructure.db.models import CloneBot

log = logging.getLogger(__name__)


async def _activate(bot: Bot, set_menu: Callable[[Bot], Awaitable[None]] | None = None) -> bool:
    """Klon uchun webhook + buyruq menyusini o'rnatadi.

    Qaytaradi: webhook MUVAFFAQIYATLI o'rnatildimi (True). set_webhook fail bo'lsa
    False — chaqiruvchi foydalanuvchini "faollashmadi" deb ogohlantiradi (jimgina
    o'lik klon oldini). webhook_base_url bo'sh (API-only rejim) → True (qiladigan ish yo'q).
    """
    ok = True
    if settings.webhook_base_url:
        url = settings.webhook_base_url.rstrip("/") + f"/webhook/{bot.id}"
        try:
            await bot.set_webhook(
                url=url,
                secret_token=settings.webhook_secret,
                allowed_updates=registry.ALLOWED_UPDATES,
                drop_pending_updates=True,
                request_timeout=10,
            )
        except Exception:
            log.error("clone webhook.setup failed bot_id=%s", bot.id, exc_info=True)
            ok = False
    if set_menu is not None:  # presentation (buyruq menyusi) chaqiruvchidan keladi
        try:
            await set_menu(bot)  # non-fatal — menyu bo'lmasa ham bot ishlaydi
        except Exception:
            log.warning("clone setup_commands failed bot_id=%s", bot.id, exc_info=True)
    return ok


async def provision_clone(
    session: AsyncSession,
    token: str,
    owner_user_id: int,
    username: str | None = None,
    *,
    set_menu: Callable[[Bot], Awaitable[None]] | None = None,
) -> tuple[Bot, bool]:
    """Managed bot tokenidan klon yaratadi: DB → registry → webhook + menyu.

    DB commit REGISTRY'dan OLDIN (commit fail bo'lsa registry'da yetim Bot qolmaydi).
    Qaytaradi: (bot, activated) — activated=False bo'lsa webhook o'rnatilmadi.
    """
    bot_id = int(token.split(":", 1)[0])
    enc = encrypt_secret(token)  # DB'ga shifrlangan holda yoziladi
    row = await session.get(CloneBot, bot_id)
    if row is None:
        session.add(
            CloneBot(
                bot_id=bot_id,
                owner_user_id=owner_user_id,
                username=username,
                token=enc,
            )
        )
    else:
        row.token, row.owner_user_id, row.username = enc, owner_user_id, username
    await session.commit()  # avval DB (yetim registry oldini)
    bot = registry.register_bot(token)  # so'ng registry (token rotation'ni ham hal qiladi)
    activated = await _activate(bot, set_menu)
    log.info("clone provisioned bot_id=%s owner=%s activated=%s", bot_id, owner_user_id, activated)
    return bot, activated


async def load_clones(session: AsyncSession) -> int:
    """Startup: saqlangan klon tokenlarni registry'ga qayta yuklaydi (webhook lifespan'da).

    Har token ALOHIDA try/except — bitta buzuq token qolganlarini to'xtatmaydi.
    Qaytaradi: muvaffaqiyatli yuklangan klonlar soni.
    """
    rows = (await session.execute(select(CloneBot))).scalars().all()
    loaded = 0
    for row in rows:
        try:
            registry.register_bot(decrypt_secret(row.token))
            loaded += 1
        except Exception:
            log.error("clone load skipped bot_id=%s (bad token)", row.bot_id, exc_info=True)
    if loaded:
        log.info("clone bots loaded: %d/%d", loaded, len(rows))
    return loaded
