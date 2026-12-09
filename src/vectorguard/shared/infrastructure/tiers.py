"""Tarif limiti uchun DB sanashi: guruhdagi yozuvlar soni (kalit bo'yicha)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import (
    BlacklistWord,
    KeywordFilter,
    Lock,
    Note,
)

# key → model (limit hisoblash uchun)
_MODELS: dict[str, Any] = {
    "blocklist": BlacklistWord,
    "filters": KeywordFilter,
    "locks": Lock,
    "notes": Note,
}


async def count_for_key(session: AsyncSession, key: str, chat_id: int) -> int | None:
    """Guruhdagi `key` turidagi yozuvlar soni. Noma'lum kalit uchun None."""
    model = _MODELS.get(key)
    if model is None:
        return None
    count = await session.scalar(
        select(func.count()).select_from(model).where(model.group_id == chat_id)
    )
    return int(count or 0)
