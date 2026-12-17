"""FastAPI app — yagona server: webhook + verify + WebApp static + health.

Production: webhook rejimi (WEBHOOK_BASE_URL sozlangan).
Dev (webhook'siz): faqat verify + WebApp; bot alohida polling bilan ishlaydi.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from aiogram import Dispatcher
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from vectorguard.api.presentation.routes import register_routes
from vectorguard.config import settings
from vectorguard.modules.admin_ux.presentation import handlers as admin_ux
from vectorguard.modules.antiad.presentation import handlers as antiad
from vectorguard.modules.commands.presentation import handlers as commands
from vectorguard.modules.connections.presentation import handlers as connections
from vectorguard.modules.dashboard.presentation.routes import router as dashboard_router
from vectorguard.modules.emoji_admin.presentation import handlers as emoji_admin
from vectorguard.modules.federation.presentation import handlers as federation
from vectorguard.modules.filters.presentation import handlers as filters
from vectorguard.modules.guest.presentation import handlers as guest
from vectorguard.modules.join_request.presentation import handlers as join_request
from vectorguard.modules.locks.presentation import handlers as locks
from vectorguard.modules.membership.presentation import handlers as membership
from vectorguard.modules.moderation.presentation import handlers as moderation
from vectorguard.modules.monetize.presentation import handlers as monetize
from vectorguard.modules.open_captcha.presentation import handlers as open_captcha
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.modules.pins.presentation import handlers as pins
from vectorguard.modules.security.presentation import handlers as security
from vectorguard.modules.verification.presentation.routes import router as verify_router
from vectorguard.runtime.jobs import (
    _announce_loop,
    _digest_loop,
    _sweep_loop,
)
from vectorguard.shared.infrastructure.antiflood import AntiFloodMiddleware
from vectorguard.shared.infrastructure.core import registry
from vectorguard.shared.infrastructure.core.cache import close_cache
from vectorguard.shared.infrastructure.core.context_aiogram import (
    HandlerLogContext,
    UpdateLogContext,
)
from vectorguard.shared.infrastructure.core.context_asgi import RequestLogContext
from vectorguard.shared.infrastructure.core.logging import configure_logging
from vectorguard.shared.infrastructure.core.registry import (
    all_bots,
    build_bots,
    close_bots,
)
from vectorguard.shared.infrastructure.db import async_session_factory
from vectorguard.shared.infrastructure.db.migrate import upgrade_to_head
from vectorguard.shared.infrastructure.monitoring.ops import (
    build_ops_app,
    ops_port,
    start_ops_server,
    stop_ops_server,
)
from vectorguard.shared.infrastructure.monitoring.wiring import build_heartbeat, init_sentry
from vectorguard.shared.presentation.activity import ActivityMiddleware
from vectorguard.shared.presentation.cleancmd import CleanCommandMiddleware
from vectorguard.shared.presentation.menu import setup_commands
from vectorguard.shared.presentation.middleware import DbSessionMiddleware
from vectorguard.shared.presentation.security_headers import SecurityHeadersMiddleware

log = logging.getLogger(__name__)


def _build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    # Log context (request/update ids on every line): outermost, before the other middlewares
    dp.update.outer_middleware(UpdateLogContext())
    dp.message.middleware(HandlerLogContext())
    dp.callback_query.middleware(HandlerLogContext())
    # O'z MAU/DAU hisoblagichimiz (Telegram MAU'ni API'da bermaydi) — OUTER, fail-open
    dp.update.outer_middleware(ActivityMiddleware())
    dp.update.middleware(DbSessionMiddleware())
    # Anti-flood: HAR guruh xabarini kuzatadi (OUTER — handler mos kelmasa ham ishlaydi)
    dp.message.outer_middleware(AntiFloodMiddleware())
    # Clean commands — handler tugagach buyruq xabarini o'chiradi (yoqilgan guruhda)
    dp.message.outer_middleware(CleanCommandMiddleware())
    # W7 — o'chirilgan buyruqlarni non-adminlar uchun bloklaydi (handler'gacha)
    dp.message.middleware(admin_ux.DisableMiddleware())
    # Panel callback authz — presser guruh admini ekanini har safar tekshiradi
    dp.callback_query.outer_middleware(panel.PanelAuthMiddleware())
    dp.include_router(join_request.router)
    dp.include_router(guest.router)  # G6 guest mode "Bu reklamami?"
    dp.include_router(open_captcha.router)  # G2-A guruh ichidagi captcha (oc: callback)
    dp.include_router(membership.router)
    dp.include_router(panel.router)
    dp.include_router(connections.router)  # /connect — DM'dan guruh panelini ochish
    dp.include_router(moderation.router)
    dp.include_router(security.router)  # captcha/antiraid/antiflood config buyruqlari
    dp.include_router(federation.router)  # W6 fed CRUD/fban/subs/admin
    dp.include_router(admin_ux.router)  # W7 approval/disable/import-export/privacy
    dp.include_router(monetize.router)  # W8 tier/upgrade/Stars/clone
    dp.include_router(emoji_admin.router)  # ROOT: custom emoji sozlash
    # pins: linked-kanal avto-forward postlari (cleanlinked/antichannelpin) — antiad/locks'dan OLDIN
    dp.include_router(pins.router)
    # antiad: reklama skaneri locks/filters'dan OLDIN — reklama topilmasa SkipHandler
    # (aks holda locks'ning url qulfi reklamani jimgina o'chirib, grace oqimini yutardi)
    dp.include_router(antiad.router)
    # locks: enforcement filters.scan'dan OLDIN; qulf topilmasa SkipHandler → filters ishlaydi
    dp.include_router(locks.router)
    dp.include_router(filters.router)
    dp.include_router(commands.router)
    return dp


def create_app() -> FastAPI:
    dp = _build_dispatcher()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(settings.log_level)  # structlog JSON; LOG_FORMAT=console locally

        # DB — alembic migratsiyalarni head'gacha qo'llaydi (schema versioning)
        await upgrade_to_head()

        # Emoji registry — katalog + slotlarni seed qiladi va DB'dan yuklaydi (custom emoji)
        try:
            from vectorguard.shared.infrastructure.emoji import seed_emoji

            async with async_session_factory() as s:
                await seed_emoji(s)
        except Exception:
            log.warning("emoji seed/load failed (defaults ishlatiladi)", exc_info=True)

        # Bot registry (in-memory — tashqi chaqiruvsiz, xato bermaydi)
        bots = build_bots()
        app.state.dp = dp

        # White-label klon botlarni registry'ga yuklash (webhook quyidagi tsiklda)
        try:
            from vectorguard.modules.clone.infrastructure.clone import load_clones

            async with async_session_factory() as s:
                await load_clones(s)
        except Exception:
            log.warning("clone load failed (non-critical)", exc_info=True)

        # NON-CRITICAL: buyruq menyusi (/ ro'yxati). Telegram API vaqtincha xato bersa
        # ham startup TO'XTAMAYDI — bot /verify, /health, webhook'ga xizmat qilaveradi
        # va keyingi startda menyuni qayta ro'yxatdan o'tkazadi.
        for bot in bots.values():
            try:
                await setup_commands(bot)
            except Exception:
                log.warning("setup_commands failed bot_id=%s (non-critical)", bot.id, exc_info=True)
            # Bot API 10.5: guruh egalari botni join so'rovlarni qayta ishlashga tayinlay
            # olishi uchun (guard-bot oqimi, query_id). Idempotent.
            try:
                await bot.set_my_settings(supports_join_request_queries=True)
            except Exception:
                log.warning(
                    "set_my_settings failed bot_id=%s (non-critical)", bot.id, exc_info=True
                )

        # NON-CRITICAL: webhook o'rnatish. Tarmoq/tunnel tayyor bo'lmasa yoki Telegram
        # sekin bo'lsa (request_timeout=10) — log qilib davom etamiz, keyingi startda qayta.
        if settings.webhook_base_url:
            for bot_id, bot in bots.items():
                url = settings.webhook_base_url.rstrip("/") + f"/webhook/{bot_id}"
                try:
                    await bot.set_webhook(
                        url=url,
                        secret_token=settings.webhook_secret,
                        allowed_updates=registry.ALLOWED_UPDATES,
                        drop_pending_updates=True,
                        request_timeout=10,
                    )
                    me = await bot.get_me()
                    log.info("webhook.set bot=@%s url=%s", me.username, url)
                except Exception:
                    log.error(
                        "webhook.setup failed bot_id=%s — keyingi startda qayta urinadi",
                        bot_id,
                        exc_info=True,
                    )
        else:
            log.info("WEBHOOK_BASE_URL bo'sh — webhook o'rnatilmadi (API-only rejim)")

        # Monitoring (0007): Sentry when SENTRY_DSN is set; heartbeat of the main bot.
        init_sentry()
        heartbeat = build_heartbeat()
        app.state.heartbeat = heartbeat
        heartbeat_stop = asyncio.Event()
        heartbeat_task = asyncio.create_task(heartbeat.run(heartbeat_stop))
        ops = None
        port = ops_port(settings.ops_port)
        if port is not None:
            ops = await start_ops_server(
                build_ops_app(lambda: getattr(app.state, "heartbeat", None)), port
            )

        # Timeout sweeper + haftalik digest
        sweep_task = asyncio.create_task(_sweep_loop())
        digest_task = asyncio.create_task(_digest_loop())
        announce_task = asyncio.create_task(_announce_loop())

        try:
            yield
        finally:
            heartbeat_stop.set()
            await stop_ops_server(ops)
            for task in (heartbeat_task, sweep_task, digest_task, announce_task):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            # Anti-reklama grace vazifalari (asyncio.sleep'da kutayotganlar) — bekor
            # qilamiz, aks holda ular DB sessiyasini engine yopilgandan keyin ochardi.
            await antiad.cancel_tasks()
            if settings.webhook_base_url:
                for bot in all_bots():
                    with contextlib.suppress(Exception):
                        await bot.delete_webhook()
            await close_bots()
            await close_cache()  # Redis ulanishini yopish (agar ishlatilgan bo'lsa)

    app = FastAPI(title="VectorGuard API", docs_url=None, redoc_url=None, lifespan=lifespan)

    # Xavfsizlik header'lari (C13/C14/C15) — eng tashqi qatlam: har javobga qo'llanadi.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLogContext)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://web.telegram.org", "https://telegram.org"],
        allow_methods=["POST", "GET"],
        allow_headers=["Content-Type"],
    )

    app.include_router(verify_router)
    app.include_router(dashboard_router)

    # D03 — API versiyalash: /api/v1/dashboard/* aliaslari (eski /api/dashboard/* mos qoladi)
    for route in list(dashboard_router.routes):
        if isinstance(route, APIRoute) and route.path.startswith("/api/dashboard/"):
            app.add_api_route(
                route.path.replace("/api/dashboard/", "/api/v1/dashboard/"),
                route.endpoint,
                methods=list(route.methods or []),
            )

    register_routes(app, dp)

    return app
