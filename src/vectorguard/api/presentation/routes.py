"""FastAPI app — yagona server: webhook + verify + WebApp static + health.

Production: webhook rejimi (WEBHOOK_BASE_URL sozlangan).
Dev (webhook'siz): faqat verify + WebApp; bot alohida polling bilan ishlaydi.
"""

import logging
import pathlib
import time
from io import BytesIO

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from vectorguard.config import settings
from vectorguard.shared.infrastructure.alerting import alert_admin
from vectorguard.shared.infrastructure.core.registry import (
    get_bot,
)
from vectorguard.shared.infrastructure.db import Group, async_session_factory
from vectorguard.shared.infrastructure.monitoring.ops import health_payload

log = logging.getLogger(__name__)

WEBAPP_DIR = pathlib.Path(__file__).parents[2] / "webapp"

# Guruh avatar keshi: chat_id → (monotonic_ts, jpeg_bytes). TTL 1 soat.
# Bo'sh bytes = "rasm yo'q" (qayta-qayta get_chat qilmaslik uchun negativ kesh ham).
_gphoto_cache: dict[int, tuple[float, bytes]] = {}
_GPHOTO_TTL = 3600.0


# Webhook path: /webhook/{bot_id} — bot_id URL'da, secret token header'da
WEBHOOK_PATH_TMPL = "/webhook/{bot_id}"


def register_routes(app: FastAPI, dp: Dispatcher) -> None:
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
        # Public port: the production watchdog reads this (unchanged). /ready, /metrics: ops port.
        return await health_payload()
