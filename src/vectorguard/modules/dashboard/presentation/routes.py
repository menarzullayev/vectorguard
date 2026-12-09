"""Mini App dashboard API — initData bilan autentifikatsiya qilingan endpointlar.

Frontend (webapp/dashboard.html) shu API'ni chaqiradi: admin guruhlari, guruh
statistikasi + sozlamalari (o'qish/yozish). Har so'rov Telegram WebApp initData
(HMAC) bilan tekshiriladi; guruh amallari uchun foydalanuvchi admin ekani ham.
Frontend-agnostik: xuddi shu API'ni Next.js ham ishlatishi mumkin.
"""

import json
import logging
import time
import urllib.parse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from vectorguard.modules.verification.application.verification import validate_init_data
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.audit import audit_admin
from vectorguard.shared.infrastructure.core.registry import all_bots
from vectorguard.shared.infrastructure.db import Group, async_session_factory
from vectorguard.shared.infrastructure.db.models import RULES_TEXT_MAX, WELCOME_MESSAGE_MAX

router = APIRouter()
log = logging.getLogger(__name__)

# Yozishga ruxsat etilgan sozlamalar (whitelist) — tur bilan.
_STR_FIELDS = {"welcome_message", "rules_text"}
_STR_MAX = {"welcome_message": WELCOME_MESSAGE_MAX, "rules_text": RULES_TEXT_MAX}
# int maydon -> (min, max)
_INT_FIELDS = {"verify_timeout_min": (1, 60), "warn_limit": (1, 10), "flood_max": (3, 50)}
_BOOL_FIELDS = {
    "clean_service",
    "filter_links",
    "antiad_enabled",
    "admin_error",
    "anon_admin",
    "antiraid_auto",
}
# enum maydon -> ruxsat etilgan qiymatlar
_ENUM_FIELDS = {
    "captcha_mode": ("slider", "button", "math"),
    "warn_action": ("mute", "ban", "kick"),
}
_LANG_FIELD = "language"


# ── Rate limiting (audit D05) — foydalanuvchi bo'yicha sliding-window ──────────
# Tunnel orqasida client IP befoyda (hamma so'rov tunnel IP'dan) → initData user_id
# bo'yicha cheklaymiz. Default: 30 yozuv / 60s. In-memory (yagona instans).
_RATE_MAX = 30
_RATE_WINDOW = 60.0
_rate_hits: dict[int, list[float]] = {}


def _rate_limit(uid: int) -> None:
    """uid oynada limitdan oshsa HTTP 429. Yozuv endpointlarida chaqiriladi."""
    now = time.monotonic()
    hits = [t for t in _rate_hits.get(uid, []) if now - t < _RATE_WINDOW]
    if len(hits) >= _RATE_MAX:
        raise HTTPException(status_code=429, detail="Too many requests")
    hits.append(now)
    _rate_hits[uid] = hits


def _user_id(init_data: str) -> int | None:
    """initData HMAC to'g'ri bo'lsa user_id, aks holda None."""
    if not validate_init_data(init_data):
        return None
    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    try:
        user = json.loads(params.get("user", "{}"))
    except json.JSONDecodeError:
        return None
    uid = user.get("id")
    return int(uid) if uid else None


async def _is_admin_of(user_id: int, group_id: int) -> bool:
    """Foydalanuvchi shu guruhda admin/creator (biror bot orqali tekshiriladi)."""
    for bot in all_bots():
        try:
            m = await bot.get_chat_member(group_id, user_id)
        except Exception:
            log.debug("get_chat_member failed group=%s", group_id, exc_info=True)
            continue
        return m.status in ("administrator", "creator")
    return False


async def _admin_groups(user_id: int) -> list[Group]:
    async with async_session_factory() as session:
        groups = (
            (await session.execute(select(Group).where(Group.bot_present.is_(True))))
            .scalars()
            .all()
        )
    return [g for g in groups if await _is_admin_of(user_id, g.id)]


# ── Request modellari ─────────────────────────────────────────────────────────


class InitReq(BaseModel):
    init_data: str


class GroupReq(BaseModel):
    init_data: str
    group_id: int


class SettingReq(BaseModel):
    init_data: str
    group_id: int
    field: str
    value: object


# ── Endpointlar ───────────────────────────────────────────────────────────────


@router.post("/api/dashboard/groups")
async def api_groups(body: InitReq) -> dict[str, object]:
    uid = _user_id(body.init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    groups = await _admin_groups(uid)
    return {
        "groups": [{"id": g.id, "title": g.title} for g in groups],
        "add_url": await _add_url(),
        "lang": await _dashboard_lang(body.init_data, uid),
    }


async def _dashboard_lang(init_data: str, user_id: int) -> str:
    """Same rule as the bot: the language picked in /start, else Telegram's language_code."""
    from types import SimpleNamespace

    from vectorguard.shared.infrastructure.user_lang import resolve_lang

    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    try:
        code = json.loads(params.get("user", "{}")).get("language_code")
    except json.JSONDecodeError, AttributeError:
        code = None
    async with async_session_factory() as session:
        # reason: resolve_lang takes a user-like object
        return await resolve_lang(session, SimpleNamespace(id=user_id, language_code=code))  # type: ignore[arg-type]


async def _add_url() -> str | None:
    """G5: Main Mini App'dan "guruhga qo'shish" (admin huquqlari + ref=app)."""
    from vectorguard.shared.domain.growth import add_to_group_url
    from vectorguard.shared.infrastructure.core.registry import all_bots

    for bot in all_bots():
        try:
            username = (await bot.me()).username
        except Exception:
            log.debug("bot.me failed", exc_info=True)
            continue
        if isinstance(username, str) and username:
            return add_to_group_url(username, "app")
    return None


@router.post("/api/dashboard/group")
async def api_group(body: GroupReq) -> dict[str, object]:
    uid = _user_id(body.init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    if not await _is_admin_of(uid, body.group_id):
        raise HTTPException(status_code=403, detail="Not an admin")
    async with async_session_factory() as session:
        g = await session.get(Group, body.group_id)
        if g is None:
            raise HTTPException(status_code=404, detail="Group not found")
        stats = await extended_stats(session, body.group_id)
        from vectorguard.shared.application.widgets import _active_preset

        settings_data = {
            "title": g.title,
            "welcome_message": g.welcome_message or "",
            "rules_text": g.rules_text or "",
            "verify_timeout_min": g.verify_timeout_min,
            "language": g.language or "",
            "clean_service": g.clean_service,
            "filter_links": g.filter_links,
            "antiad_enabled": g.antiad_enabled,
            "admin_error": g.admin_error,
            "anon_admin": g.anon_admin,
            "antiraid_auto": g.antiraid_auto,
            "captcha_mode": g.captcha_mode or "slider",
            "warn_action": g.warn_action or "mute",
            "warn_limit": g.warn_limit or 3,
            "flood_max": g.flood_max or 12,
            "verified_tag": g.verified_tag or "",
            "preset": _active_preset(g),
        }
    return {"settings": settings_data, "stats": stats}


@router.post("/api/dashboard/setting")
async def api_setting(body: SettingReq) -> dict[str, bool]:
    uid = _user_id(body.init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    if not await _is_admin_of(uid, body.group_id):
        raise HTTPException(status_code=403, detail="Not an admin")
    _rate_limit(uid)

    field, value = body.field, body.value
    async with async_session_factory() as session:
        g = await session.get(Group, body.group_id)
        if g is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if field in _STR_FIELDS:
            setattr(g, field, (str(value)[: _STR_MAX[field]]) or None)
        elif field == "verified_tag":
            from vectorguard.shared.application.member_tags import sanitize_tag

            g.verified_tag = sanitize_tag(str(value)) or None
        elif field in _INT_FIELDS:
            lo, hi = _INT_FIELDS[field]
            try:
                iv = int(str(value))
            except ValueError:
                raise HTTPException(status_code=400, detail="Bad value") from None
            setattr(g, field, max(lo, min(hi, iv)))
        elif field in _ENUM_FIELDS:
            val = str(value)
            if val not in _ENUM_FIELDS[field]:
                raise HTTPException(status_code=400, detail="Bad value")
            setattr(g, field, val)
        elif field in _BOOL_FIELDS:
            setattr(g, field, bool(value))
        elif field == _LANG_FIELD:
            code = str(value)
            g.language = code if code in ("uz", "ru", "en") else None
        else:
            raise HTTPException(status_code=400, detail="Unknown field")
        await session.commit()
        await audit_admin(session, body.group_id, uid, f"cfg_{field}", reason=str(value)[:100])

    if field == "antiad_enabled":
        from vectorguard.shared.infrastructure.antiad_cache import antiad_cache

        antiad_cache.invalidate(body.group_id)

    # filter_links o'zgarsa — filtr keshini yangilaymiz
    if field == "filter_links":
        from vectorguard.shared.infrastructure.filter_cache import filter_cache

        filter_cache.invalidate(body.group_id)
    return {"ok": True}


class PresetReq(BaseModel):
    init_data: str
    group_id: int
    level: str


@router.post("/api/dashboard/preset")
async def api_preset(body: PresetReq) -> dict[str, bool]:
    """Himoya presetini qo'llaydi (soft/medium/strict)."""
    uid = _user_id(body.init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    if not await _is_admin_of(uid, body.group_id):
        raise HTTPException(status_code=403, detail="Not an admin")
    _rate_limit(uid)
    from vectorguard.shared.application.presets import PRESETS
    from vectorguard.shared.infrastructure.antiad_cache import antiad_cache
    from vectorguard.shared.presentation.presets import apply_preset

    if body.level not in PRESETS:
        raise HTTPException(status_code=400, detail="Bad level")
    async with async_session_factory() as session:
        g = await session.get(Group, body.group_id)
        if g is None:
            raise HTTPException(status_code=404, detail="Group not found")
        apply_preset(g, body.level)
        await session.commit()
        await audit_admin(session, body.group_id, uid, "cfg_preset", reason=body.level)
    antiad_cache.invalidate(body.group_id)
    return {"ok": True}


class AnnAddReq(BaseModel):
    init_data: str
    group_id: int
    text: str
    interval_hours: int


class AnnIdReq(BaseModel):
    init_data: str
    group_id: int
    ann_id: int


async def _auth_admin(init_data: str, group_id: int) -> int:
    uid = _user_id(init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    if not await _is_admin_of(uid, group_id):
        raise HTTPException(status_code=403, detail="Not an admin")
    _rate_limit(uid)
    return uid


@router.post("/api/dashboard/announcements")
async def api_anns(body: GroupReq) -> dict[str, object]:
    """Guruhning jadvalli e'lonlari ro'yxati."""
    await _auth_admin(body.init_data, body.group_id)
    from vectorguard.modules.announcements.infrastructure.announcements import list_announcements

    async with async_session_factory() as session:
        anns = await list_announcements(session, body.group_id)
        data = [
            {
                "id": a.id,
                "text": a.text,
                "interval_hours": a.interval_hours,
                "enabled": a.enabled,
            }
            for a in anns
        ]
    return {"announcements": data}


@router.post("/api/dashboard/announce_add")
async def api_ann_add(body: AnnAddReq) -> dict[str, object]:
    uid = await _auth_admin(body.init_data, body.group_id)
    from vectorguard.modules.announcements.presentation.add import add_announcement

    async with async_session_factory() as session:
        a = await add_announcement(session, body.group_id, body.text, body.interval_hours, uid)
        if a is not None:
            await audit_admin(
                session, body.group_id, uid, "ann_add", reason=f"iv={a.interval_hours}"
            )
    if a is None:
        raise HTTPException(status_code=400, detail="Limit reached")
    return {"ok": True, "id": a.id}


@router.post("/api/dashboard/announce_toggle")
async def api_ann_toggle(body: AnnIdReq) -> dict[str, object]:
    uid = await _auth_admin(body.init_data, body.group_id)
    from vectorguard.modules.announcements.infrastructure.announcements import toggle_announcement

    async with async_session_factory() as session:
        res = await toggle_announcement(session, body.ann_id, body.group_id)
        if res is not None:
            await audit_admin(session, body.group_id, uid, "ann_toggle", reason=f"id={body.ann_id}")
    return {"ok": res is not None, "enabled": bool(res)}


@router.post("/api/dashboard/announce_remove")
async def api_ann_remove(body: AnnIdReq) -> dict[str, bool]:
    uid = await _auth_admin(body.init_data, body.group_id)
    from vectorguard.modules.announcements.infrastructure.announcements import remove_announcement

    async with async_session_factory() as session:
        ok = await remove_announcement(session, body.ann_id, body.group_id)
        if ok:
            await audit_admin(session, body.group_id, uid, "ann_remove", reason=f"id={body.ann_id}")
    return {"ok": ok}
