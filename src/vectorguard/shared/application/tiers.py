"""W8 — Tier (free/core/premium) + limit enforcement.

Tarif per-guruh (Group.tier + tier_until). Muddati o'tgan bo'lsa → free.
Limitlar: blocklist/filters/locks/notes soni. Stars narxlari — /upgrade.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import (
    BlacklistWord,
    Group,
    KeywordFilter,
    Lock,
    Note,
)

TIERS = ("free", "core", "premium")

# Har tarif uchun kontent limitlari.
TIER_LIMITS: dict[str, dict[str, int]] = {
    "free": {"blocklist": 30, "filters": 15, "locks": 10, "notes": 20},
    "core": {"blocklist": 300, "filters": 150, "locks": 50, "notes": 300},
    "premium": {"blocklist": 100000, "filters": 100000, "locks": 100, "notes": 100000},
}

# Telegram Stars narxi (1 oy). XTR = Stars.
STAR_PRICES: dict[str, int] = {"core": 250, "premium": 1000}

# key → model (limit hisoblash uchun)
_MODELS: dict[str, Any] = {
    "blocklist": BlacklistWord,
    "filters": KeywordFilter,
    "locks": Lock,
    "notes": Note,
}


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite DateTime(timezone=True) tzinfo'ni yo'qotadi → UTC-aware qilib qaytaramiz
    (aks holda naive vs aware taqqoslash TypeError beradi)."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def effective_tier(group: Group | None) -> str:
    """Amaldagi tarif — muddati o'tgan bo'lsa 'free'."""
    if group is None or not group.tier or group.tier == "free":
        return "free"
    until = as_utc(group.tier_until)
    if until is not None and until <= datetime.now(UTC):
        return "free"
    return group.tier if group.tier in TIERS else "free"


def limit_for(tier: str, key: str) -> int:
    return TIER_LIMITS.get(tier, TIER_LIMITS["free"]).get(key, 0)


async def at_limit(session: AsyncSession, group: Group | None, chat_id: int, key: str) -> bool:
    """Guruh shu kontent turi bo'yicha tarif limitiga yetganmi (True = yetgan, bloklash)."""
    model = _MODELS.get(key)
    if model is None:
        return False
    limit = limit_for(effective_tier(group), key)
    count = await session.scalar(
        select(func.count()).select_from(model).where(model.group_id == chat_id)
    )
    return (count or 0) >= limit
