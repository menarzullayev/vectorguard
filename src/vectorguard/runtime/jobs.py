"""FastAPI app — yagona server: webhook + verify + WebApp static + health.

Production: webhook rejimi (WEBHOOK_BASE_URL sozlangan).
Dev (webhook'siz): faqat verify + WebApp; bot alohida polling bilan ishlaydi.
"""

import asyncio
import contextlib
import html
import logging
import time

from sqlalchemy import select

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.verification.infrastructure.verification import purge_old_modlogs
from vectorguard.modules.verification.presentation.sweep import timeout_sweep
from vectorguard.shared.infrastructure import activity
from vectorguard.shared.infrastructure.alerting import alert_admin
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.core.limiter import TelegramSendLimiter
from vectorguard.shared.infrastructure.core.metrics import active_users as active_users_g
from vectorguard.shared.infrastructure.core.metrics import reach_users_30d
from vectorguard.shared.infrastructure.core.registry import (
    all_bots,
)
from vectorguard.shared.infrastructure.db import Group, async_session_factory

log = logging.getLogger(__name__)


# Guruh avatar keshi: chat_id → (monotonic_ts, jpeg_bytes). TTL 1 soat.
# Bo'sh bytes = "rasm yo'q" (qayta-qayta get_chat qilmaslik uchun negativ kesh ham).

# Broadcast chastota chegarasi (0008.82), announce loop uchun.
_send_limiter = TelegramSendLimiter()

# Webhook path: /webhook/{bot_id} — bot_id URL'da, secret token header'da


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
    from vectorguard.shared.domain import growth as growth_rules
    from vectorguard.shared.infrastructure import growth as growth_db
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
        for g in await growth_db.due_referrals(session):
            # reason: nullable column; the query selects set rows
            referrer = int(g.referred_by)  # type: ignore[arg-type]
            g.referral_rewarded = True  # mukofot bilan bitta commit'da — takroriy berilmaydi
            applied = await growth_db.grant_referral_reward(
                session, referrer, growth_rules.REFERRAL_REWARD_DAYS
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
                    days=growth_rules.RETAIN_DAYS,
                    reward=growth_rules.REFERRAL_REWARD_DAYS,
                ),
            )
            log.info("referral reward referrer=%s group=%s applied=%s", referrer, g.id, applied)


async def _setup_reminder_job() -> None:
    """G2-B: yangi guruhlarda (14 kun) kritik sozlama muammosi bo'lsa egaga 72 soatda
    bir eslatma."""
    from datetime import UTC, datetime, timedelta

    from vectorguard.modules.setup_health.application.setup_health import has_critical, render
    from vectorguard.modules.setup_health.presentation.checks import check_group
    from vectorguard.shared.domain.growth import add_to_group_url
    from vectorguard.shared.domain.time import as_utc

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
                    # reason: nullable column; the query selects set rows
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
                    # reason: nullable column; the query selects set rows
                    await _send_to_owner(g.owner_user_id, body)  # type: ignore[arg-type]
        except Exception:
            log.exception("digest error")
            await alert_admin("Digest loop xato", dedup_key="digest")


async def _announce_loop() -> None:
    """Jadvalli e'lonlar — muddati kelganlarini guruhga yuboradi (har ~60s)."""
    from datetime import UTC, datetime

    from vectorguard.modules.announcements.application.announcements import next_run
    from vectorguard.modules.announcements.infrastructure.announcements import due_announcements

    while True:
        await asyncio.sleep(60)
        try:
            async with async_session_factory() as session:
                due = await due_announcements(session, datetime.now(UTC))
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
                    a.next_run_at = next_run(a.interval_hours)
                if due:
                    await session.commit()
        except Exception:
            log.exception("announce loop error")
            await alert_admin("Announce loop xato", dedup_key="announce")
