"""FastAPI app — yagona server: webhook + verify + WebApp static + health.

Production: webhook rejimi (WEBHOOK_BASE_URL sozlangan).
Dev (webhook'siz): faqat verify + WebApp; bot alohida polling bilan ishlaydi.
"""

import asyncio
import contextlib
import html
import logging
import pathlib
import time
from collections.abc import AsyncIterator
from io import BytesIO

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select, text

from vectorguard.config import settings
from vectorguard.i18n import t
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
from vectorguard.modules.security.presentation import handlers as security
from vectorguard.modules.verification.application.verification import (
    purge_old_modlogs,
    timeout_sweep,
)
from vectorguard.modules.verification.presentation.routes import router as verify_router
from vectorguard.shared.application import activity
from vectorguard.shared.application.alerting import alert_admin
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.antiflood import AntiFloodMiddleware
from vectorguard.shared.infrastructure.core import registry
from vectorguard.shared.infrastructure.core.cache import close_cache
from vectorguard.shared.infrastructure.core.context_aiogram import (
    HandlerLogContext,
    UpdateLogContext,
)
from vectorguard.shared.infrastructure.core.context_asgi import RequestLogContext
from vectorguard.shared.infrastructure.core.limiter import TelegramSendLimiter
from vectorguard.shared.infrastructure.core.logging import configure_logging
from vectorguard.shared.infrastructure.core.metrics import active_groups, reach_users_30d
from vectorguard.shared.infrastructure.core.metrics import active_users as active_users_g
from vectorguard.shared.infrastructure.core.registry import (
    all_bots,
    build_bots,
    close_bots,
    get_bot,
)
from vectorguard.shared.infrastructure.db import Group, async_session_factory
from vectorguard.shared.infrastructure.db.migrate import upgrade_to_head
from vectorguard.shared.presentation.activity import ActivityMiddleware
from vectorguard.shared.presentation.cleancmd import CleanCommandMiddleware
from vectorguard.shared.presentation.menu import setup_commands
from vectorguard.shared.presentation.middleware import DbSessionMiddleware
from vectorguard.shared.presentation.security_headers import SecurityHeadersMiddleware

log = logging.getLogger(__name__)

WEBAPP_DIR = pathlib.Path(__file__).parent.parent / "webapp"

# Guruh avatar keshi: chat_id → (monotonic_ts, jpeg_bytes). TTL 1 soat.
# Bo'sh bytes = "rasm yo'q" (qayta-qayta get_chat qilmaslik uchun negativ kesh ham).
_gphoto_cache: dict[int, tuple[float, bytes]] = {}
_GPHOTO_TTL = 3600.0

# Broadcast chastota chegarasi (0008.82), announce loop uchun.
_send_limiter = TelegramSendLimiter()

# Webhook path: /webhook/{bot_id} — bot_id URL'da, secret token header'da
WEBHOOK_PATH_TMPL = "/webhook/{bot_id}"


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
            from vectorguard.shared.emoji import seed_emoji

            async with async_session_factory() as s:
                await seed_emoji(s)
        except Exception:
            log.warning("emoji seed/load failed (defaults ishlatiladi)", exc_info=True)

        # Bot registry (in-memory — tashqi chaqiruvsiz, xato bermaydi)
        bots = build_bots()
        app.state.dp = dp

        # White-label klon botlarni registry'ga yuklash (webhook quyidagi tsiklda)
        try:
            from vectorguard.modules.clone.application.clone import load_clones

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

        # Timeout sweeper + haftalik digest
        # Monitoring (0007): Sentry when SENTRY_DSN is set; heartbeat of the main bot.
        from vectorguard.shared.infrastructure.monitoring.wiring import build_heartbeat, init_sentry

        init_sentry()
        heartbeat = build_heartbeat()
        app.state.heartbeat = heartbeat
        heartbeat_stop = asyncio.Event()
        heartbeat_task = asyncio.create_task(heartbeat.run(heartbeat_stop))
        sweep_task = asyncio.create_task(_sweep_loop())
        digest_task = asyncio.create_task(_digest_loop())
        announce_task = asyncio.create_task(_announce_loop())

        try:
            yield
        finally:
            heartbeat_stop.set()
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

    @app.get("/api/version")
    async def api_version() -> dict[str, str]:
        return {"api": "v1", "version": "1.0.0"}

    # ── Webhook ────────────────────────────────────────────────────────────
    @app.post(WEBHOOK_PATH_TMPL)
    async def telegram_webhook(
        bot_id: int,
        request: Request,
        x_telegram_bot_api_secret_token: str = Header(default=""),
    ) -> dict[str, bool]:
        if x_telegram_bot_api_secret_token != settings.webhook_secret:
            raise HTTPException(status_code=403, detail="Bad secret token")

        bot: Bot | None = get_bot(bot_id)
        if bot is None:
            raise HTTPException(status_code=404, detail="Unknown bot")

        data = await request.json()
        # Bot API 10.4 widget_query — aiogram qamramaydi, aiogram'dan oldin ushlaymiz.
        if "widget_query" in data:
            from vectorguard.modules.dashboard.presentation.widget_query import handle_widget_query

            async with async_session_factory() as s:
                try:
                    await handle_widget_query(bot, data["widget_query"], s)
                except Exception:
                    log.exception("widget_query failed bot_id=%s", bot_id)
            return {"ok": True}
        update = Update.model_validate(data, context={"bot": bot})
        try:
            await request.app.state.dp.feed_update(bot, update)
        except Exception:
            # Handler xatosi 500 qaytarmasin: Telegram bir xil update'ni kunlab qayta
            # yuborib (retry storm) loglarni to'ldiradi. Log qilamiz va 200 qaytaramiz —
            # bitta update yo'qolgani abadiy qayta urinishdan yaxshiroq.
            log.exception(
                "webhook feed_update failed bot_id=%s update_id=%s type=%s",
                bot_id,
                update.update_id,
                type(update.event).__name__,
            )
            await alert_admin(
                f"Webhook handler xato (bot={bot_id}, type={type(update.event).__name__})",
                dedup_key=f"wh:{bot_id}",
            )
        return {"ok": True}

    # ── WebApp static ────────────────────────────────────────────────────────
    @app.get("/webapp/index.html")
    async def webapp() -> FileResponse:
        return FileResponse(WEBAPP_DIR / "index.html", media_type="text/html")

    @app.get("/webapp/gphoto")
    async def group_photo(cid: int, bid: int) -> Response:
        # Guruh avatarini qaytaradi (slider WebApp konteksti uchun). Faqat bot
        # qo'riqlaydigan guruhlar (DB'da Group bor) — ixtiyoriy enumeratsiya oldini.
        async with async_session_factory() as s:
            grp = await s.get(Group, cid)
        if grp is None:
            raise HTTPException(status_code=404, detail="unknown group")
        now = time.monotonic()
        hit = _gphoto_cache.get(cid)
        data = hit[1] if hit is not None and now - hit[0] < _GPHOTO_TTL else None
        if data is None:
            data = b""
            bot: Bot | None = get_bot(bid)
            if bot is not None:
                try:
                    chat = await bot.get_chat(cid)
                    if chat.photo is not None:
                        buf = await bot.download(chat.photo.small_file_id)
                        if isinstance(buf, BytesIO):
                            data = buf.getvalue()
                except Exception:
                    log.debug("gphoto fetch failed cid=%s bid=%s", cid, bid, exc_info=True)
            _gphoto_cache[cid] = (now, data)
        if not data:
            raise HTTPException(status_code=404, detail="no photo")
        return Response(
            content=data,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/webapp/dashboard.html")
    async def dashboard_page() -> FileResponse:
        return FileResponse(WEBAPP_DIR / "dashboard.html", media_type="text/html")

    @app.get("/webapp/privacy.html")
    async def privacy_page() -> FileResponse:
        return FileResponse(WEBAPP_DIR / "privacy.html", media_type="text/html")

    @app.get("/webapp/banner.png")
    async def banner_img() -> FileResponse:
        # Reklama banneri — sendRichMessage <img src> uchun public URL.
        return FileResponse(WEBAPP_DIR / "banner.png", media_type="image/png")

    @app.get("/api/policy")
    async def policy_data() -> JSONResponse:
        # Maxfiylik siyosati matni (uz/ru/en) — privacy.html shundan o'qiydi (single source).
        from vectorguard.shared.presentation import privacy_content as pc

        return JSONResponse(pc.raw_langs())

    @app.get("/health")
    async def health() -> dict[str, object]:
        # DB ping + bot soni — monitoring/liveness uchun
        db_ok = True
        try:
            async with async_session_factory() as s:
                await s.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        return {"ok": db_ok, "db": "up" if db_ok else "down", "bots": len(all_bots())}

    @app.get("/ready")
    async def ready() -> Response:
        # Readiness for the process supervisor and Healthchecks: DB and Telegram (see monitoring).
        heartbeat = getattr(app.state, "heartbeat", None)
        if heartbeat is None:
            return JSONResponse({"ok": False, "starting": True}, status_code=503)
        state = await heartbeat.readiness()
        return JSONResponse(state.as_dict(), status_code=200 if state.ok else 503)

    @app.get("/metrics")
    async def metrics() -> Response:
        # Faol guruhlar gauge'ini yangilaymiz (bot admin bo'lgan guruhlar)
        try:
            async with async_session_factory() as s:
                n = await s.scalar(
                    select(func.count()).select_from(Group).where(Group.bot_present.is_(True))
                )
            active_groups.set(n or 0)
        except Exception:
            log.exception("metrics: active_groups yangilanmadi")
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


async def _sweep_loop() -> None:
    # Ketma-ket xatolarda backoff: buzuq DB'ni har 60s da urish o'rniga
    # 60→120→240→…→3600s. Bir xil xatoni bir marta to'liq traceback bilan,
    # keyingi takrorlarni bir qatorli log qilamiz (37x traceback spam'i oldi olinadi).
    fails = 0
    last_key: str | None = None
    last_purge = 0.0
    last_gauges = 0.0
    last_referrals = 0.0
    while True:
        delay = 60 if fails == 0 else min(60 * (2**fails), 3600)
        await asyncio.sleep(delay)
        try:
            async with async_session_factory() as session:
                n = await timeout_sweep(session)
            if n:
                log.info("Timeout sweep: declined %s requests", n)
            if time.monotonic() - last_purge >= 86400:
                async with async_session_factory() as session:
                    purged = await purge_old_modlogs(session, settings.modlog_retention_days)
                    purged_act = await activity.purge(session, settings.activity_retention_days)
                last_purge = time.monotonic()
                if purged or purged_act:
                    log.info("retention: mod_logs=%s user_activity=%s purged", purged, purged_act)
            if time.monotonic() - last_gauges >= 600:
                async with async_session_factory() as session:
                    s = await activity.summary(session)
                for window, key in (("1d", "dau"), ("7d", "wau"), ("30d", "mau")):
                    active_users_g.labels(window=window).set(s[key])
                reach_users_30d.set(s["reach_30d"])
                last_gauges = time.monotonic()
            if time.monotonic() - last_referrals >= 6 * 3600:
                await _referral_job()
                await _setup_reminder_job()
                last_referrals = time.monotonic()
            fails = 0
            last_key = None
        except Exception as e:
            key = f"{type(e).__name__}:{e}"
            if key != last_key:
                log.exception("Sweep error")  # yangi xato — to'liq traceback
                last_key = key
                await alert_admin(f"Sweep loop xato: {key}", dedup_key="sweep")
            else:
                log.warning("Sweep error (repeat #%d): %s", fails, key)  # takror — bir qatorli
            fails += 1


async def _referral_job() -> None:
    """G4b: shartlar bajarilgan tavsiyalar uchun referrer'ga +30 kun Premium (idempotent)."""
    from vectorguard.shared.application import growth
    from vectorguard.shared.infrastructure.db.models import User

    async with async_session_factory() as session:
        pending = (
            (
                await session.execute(
                    select(Group).where(
                        Group.referred_by.is_not(None),
                        Group.referral_rewarded.is_(False),
                        Group.bot_present.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for g in pending:  # a'zolar sonini yangilash (≥20 sharti)
            for bot in all_bots():
                with contextlib.suppress(Exception):
                    g.member_count = await bot.get_chat_member_count(g.id)
                    break
        await session.commit()
        for g in await growth.due_referrals(session):
            referrer = int(g.referred_by)  # type: ignore[arg-type]
            g.referral_rewarded = True  # mukofot bilan bitta commit'da — takroriy berilmaydi
            applied = await growth.grant_referral_reward(
                session, referrer, growth.REFERRAL_REWARD_DAYS
            )
            user = await session.get(User, referrer)
            lang = (user.language if user is not None else None) or "en"
            key = "referral_reward_applied" if applied else "referral_reward_saved"
            await _send_to_owner(
                referrer,
                t(
                    key,
                    lang,
                    title=html.escape(g.title or ""),
                    days=growth.RETAIN_DAYS,
                    reward=growth.REFERRAL_REWARD_DAYS,
                ),
            )
            log.info("referral reward referrer=%s group=%s applied=%s", referrer, g.id, applied)


async def _setup_reminder_job() -> None:
    """G2-B: yangi guruhlarda (14 kun) kritik sozlama muammosi bo'lsa egaga 72 soatda
    bir eslatma."""
    from datetime import UTC, datetime, timedelta

    from vectorguard.modules.setup_health.application.setup_health import (
        check_group,
        has_critical,
        render,
    )
    from vectorguard.shared.application.growth import add_to_group_url
    from vectorguard.shared.application.tiers import as_utc

    now = datetime.now(UTC)
    async with async_session_factory() as session:
        groups = (
            (
                await session.execute(
                    select(Group).where(
                        Group.bot_present.is_(True),
                        Group.owner_user_id.is_not(None),
                        Group.created_at >= now - timedelta(days=14),
                    )
                )
            )
            .scalars()
            .all()
        )
        for g in groups:
            last = as_utc(g.setup_reminded_at)
            if last is not None and now - last < timedelta(hours=72):
                continue
            for bot in all_bots():
                try:
                    checks = await check_group(bot, g.id)
                except Exception:
                    log.debug("reminder check failed group=%s", g.id, exc_info=True)
                    continue
                if has_critical(checks):
                    me = await bot.me()
                    lang = g.language or "en"
                    text = (
                        t("setup_reminder", lang, title=html.escape(g.title or ""))
                        + "\n\n"
                        + render(
                            checks, lang, g.title or "", add_to_group_url(me.username or "", "fix")
                        )
                    )
                    await _send_to_owner(g.owner_user_id, text)  # type: ignore[arg-type]
                    g.setup_reminded_at = now
                break
        await session.commit()


async def _send_to_owner(user_id: int, text: str) -> bool:
    """Egaga birinchi ishlaydigan bot orqali DM (owner qaysi botni ishga tushirgani noaniq)."""
    for bot in all_bots():
        with contextlib.suppress(Exception):
            await bot.send_message(user_id, text)
            return True
    return False


async def _digest_loop() -> None:
    """Haftalik digest — har guruh egasiga kengaytirilgan statistika DM qiladi."""
    if not settings.digest_enabled:
        return
    interval = settings.digest_interval_days * 86400
    while True:
        await asyncio.sleep(interval)
        try:
            async with async_session_factory() as session:
                groups = (
                    (
                        await session.execute(
                            select(Group).where(
                                Group.bot_present.is_(True), Group.owner_user_id.is_not(None)
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for g in groups:
                    lang = g.language or "en"
                    stats = await extended_stats(session, g.id)
                    body = (
                        t("digest_title", lang, title=html.escape(g.title))
                        + "\n\n"
                        + t("stats_ext_body", lang, **stats)
                    )
                    await _send_to_owner(g.owner_user_id, body)  # type: ignore[arg-type]
        except Exception:
            log.exception("digest error")
            await alert_admin("Digest loop xato", dedup_key="digest")


async def _announce_loop() -> None:
    """Jadvalli e'lonlar — muddati kelganlarini guruhga yuboradi (har ~60s)."""
    from vectorguard.modules.announcements.application.announcements import (
        due_announcements,
        reschedule,
    )

    while True:
        await asyncio.sleep(60)
        try:
            async with async_session_factory() as session:
                due = await due_announcements(session)
                for a in due:
                    for bot in all_bots():
                        try:
                            # 0008.82: guruhga yuborish chastotasi Telegram limitidan oshmasin
                            async with _send_limiter.slot(a.group_id):
                                # parse_mode=None: e lon xom admin matni, HTML parse buzmasin
                                await bot.send_message(a.group_id, a.text, parse_mode=None)
                            break
                        except Exception:
                            log.debug("announce send failed group=%s", a.group_id, exc_info=True)
                            continue
                    reschedule(a)
                if due:
                    await session.commit()
        except Exception:
            log.exception("announce loop error")
            await alert_admin("Announce loop xato", dedup_key="announce")
