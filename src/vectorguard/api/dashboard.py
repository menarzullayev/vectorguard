"""Mini App dashboard API — initData bilan autentifikatsiya qilingan endpointlar.

Frontend (webapp/dashboard.html) shu API'ni chaqiradi: admin guruhlari, guruh
statistikasi + sozlamalari (o'qish/yozish). Har so'rov Telegram WebApp initData
(HMAC) bilan tekshiriladi; guruh amallari uchun foydalanuvchi admin ekani ham.
Frontend-agnostik: xuddi shu API'ni Next.js ham ishlatishi mumkin.
"""

import json
import urllib.parse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from vectorguard.core.registry import all_bots
from vectorguard.db import Group, async_session_factory
from vectorguard.services.analytics import extended_stats
from vectorguard.services.verification import validate_init_data

router = APIRouter()

# Yozishga ruxsat etilgan sozlamalar (whitelist) — tur bilan.
_STR_FIELDS = {"welcome_message", "rules_text"}
_INT_FIELDS = {"verify_timeout_min"}
_BOOL_FIELDS = {"clean_service", "filter_links"}
_LANG_FIELD = "language"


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
            continue
        return m.status in ("administrator", "creator")
    return False


async def _admin_groups(user_id: int) -> list[Group]:
    async with async_session_factory() as session:
        groups = (
            await session.execute(select(Group).where(Group.bot_present.is_(True)))
        ).scalars().all()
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
    return {"groups": [{"id": g.id, "title": g.title} for g in groups]}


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
        settings_data = {
            "title": g.title,
            "welcome_message": g.welcome_message or "",
            "rules_text": g.rules_text or "",
            "verify_timeout_min": g.verify_timeout_min,
            "language": g.language or "",
            "clean_service": g.clean_service,
            "filter_links": g.filter_links,
        }
    return {"settings": settings_data, "stats": stats}


@router.post("/api/dashboard/setting")
async def api_setting(body: SettingReq) -> dict[str, bool]:
    uid = _user_id(body.init_data)
    if uid is None:
        raise HTTPException(status_code=401, detail="Invalid initData")
    if not await _is_admin_of(uid, body.group_id):
        raise HTTPException(status_code=403, detail="Not an admin")

    field, value = body.field, body.value
    async with async_session_factory() as session:
        g = await session.get(Group, body.group_id)
        if g is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if field in _STR_FIELDS:
            setattr(g, field, (str(value)[:2000]) or None)
        elif field in _INT_FIELDS:
            try:
                iv = int(str(value))
            except ValueError:
                raise HTTPException(status_code=400, detail="Bad value") from None
            g.verify_timeout_min = max(1, min(60, iv))
        elif field in _BOOL_FIELDS:
            setattr(g, field, bool(value))
        elif field == _LANG_FIELD:
            code = str(value)
            g.language = code if code in ("uz", "ru", "en") else None
        else:
            raise HTTPException(status_code=400, detail="Unknown field")
        await session.commit()

    # filter_links o'zgarsa — filtr keshini yangilaymiz
    if field == "filter_links":
        from vectorguard.bot.handlers.filters import filter_cache

        filter_cache.invalidate(body.group_id)
    return {"ok": True}
