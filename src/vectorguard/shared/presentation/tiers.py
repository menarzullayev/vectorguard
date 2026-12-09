"""at_limit: tarif limiti (application) + DB sanashi (infrastructure) birlashtiriladi."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.application.tiers import (
    TierHolder,
    effective_tier,
    limit_for,
    limit_reached,
)
from vectorguard.shared.infrastructure.tiers import count_for_key


async def at_limit(session: AsyncSession, group: TierHolder | None, chat_id: int, key: str) -> bool:
    """Guruh shu kontent turi bo'yicha tarif limitiga yetganmi (True = yetgan, bloklash)."""
    count = await count_for_key(session, key, chat_id)
    if count is None:
        return False
    return limit_reached(count, limit_for(effective_tier(group), key))
