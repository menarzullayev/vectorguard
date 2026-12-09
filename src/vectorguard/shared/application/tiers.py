"""W8 — Tier (free/core/premium) qoidalari (pure): limitlar, narxlar, muddat, limit solishtirish.

Tarif per-guruh (Group.tier + tier_until). Muddati o'tgan bo'lsa → free.
DB sanashi: infrastructure/tiers.py; at_limit (birlashtirish): presentation/tiers.py.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

TIERS = ("free", "core", "premium")

# Har tarif uchun kontent limitlari (kalit = limit turi).
TIER_LIMITS: dict[str, dict[str, int]] = {
    "free": {"blocklist": 30, "filters": 15, "locks": 10, "notes": 20},
    "core": {"blocklist": 300, "filters": 150, "locks": 50, "notes": 300},
    "premium": {"blocklist": 100000, "filters": 100000, "locks": 100, "notes": 100000},
}

# Telegram Stars narxi (1 oy). XTR = Stars.
STAR_PRICES: dict[str, int] = {"core": 250, "premium": 1000}


class TierHolder(Protocol):
    """Guruh obyektining tarif maydonlari (Group modeli shunga mos keladi)."""

    @property
    def tier(self) -> str | None: ...

    @property
    def tier_until(self) -> datetime | None: ...


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite DateTime(timezone=True) tzinfo'ni yo'qotadi → UTC-aware qilib qaytaramiz
    (aks holda naive vs aware taqqoslash TypeError beradi)."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def effective_tier(group: TierHolder | None) -> str:
    """Amaldagi tarif — muddati o'tgan bo'lsa 'free'."""
    if group is None or not group.tier or group.tier == "free":
        return "free"
    until = as_utc(group.tier_until)
    if until is not None and until <= datetime.now(UTC):
        return "free"
    return group.tier if group.tier in TIERS else "free"


def limit_for(tier: str, key: str) -> int:
    return TIER_LIMITS.get(tier, TIER_LIMITS["free"]).get(key, 0)


def limit_reached(count: int, limit: int) -> bool:
    return count >= limit
