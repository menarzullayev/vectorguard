"""Bot entrypoint — DEV rejimi: bir nechta botni parallel polling.

Production'da bu ishlatilmaydi — FastAPI webhook rejimi (vectorguard.api.app) ishlaydi.
Polling va webhook bir vaqtda ishlamasligi kerak (Telegram konflikt beradi).
"""

import asyncio

import structlog

from vectorguard.config import settings
from vectorguard.runtime.app import _build_dispatcher
from vectorguard.shared.infrastructure.core.logging import configure_logging
from vectorguard.shared.infrastructure.core.registry import all_bots, build_bots
from vectorguard.shared.infrastructure.db.migrate import upgrade_to_head
from vectorguard.shared.presentation.menu import setup_commands

log = structlog.get_logger()


async def main() -> None:
    configure_logging(settings.log_level)  # structlog JSON

    await upgrade_to_head()  # alembic migratsiyalar

    build_bots()
    bots = all_bots()

    # Webhook bilan BIR XIL dispatcher (barcha routerlar/middleware — drift bo'lmasin)
    dp = _build_dispatcher()

    for bot in bots:
        me = await bot.get_me()
        supports = getattr(me, "supports_join_request_queries", None)
        log.info(
            "bot.ready", username=me.username, id=me.id, supports_join_request_queries=supports
        )
        if supports is False:
            log.warning("bot.no_join_request_queries", username=me.username)
        # Polling rejimida webhook o'chiq bo'lishi shart
        await bot.delete_webhook(drop_pending_updates=True)
        # Buyruq menyusi (/ ro'yxati)
        await setup_commands(bot)

    log.info("VectorGuard DEV polling", bot_count=len(bots))
    await dp.start_polling(
        *bots,
        allowed_updates=[
            "message",
            "chat_join_request",
            "callback_query",
            "my_chat_member",
            "chat_member",
            "pre_checkout_query",  # W8 — Stars to'lovi uchun majburiy
        ],
    )


if __name__ == "__main__":
    asyncio.run(main())
