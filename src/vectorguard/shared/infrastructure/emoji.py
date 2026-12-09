"""Custom emoji DB: registry yuklash, katalog sinxronlash, seed (emoji_slots, emoji_pack_items)."""

from __future__ import annotations

import json
import logging
import pathlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.domain.emoji import DEFAULT_SLOTS, set_slot, slot_count
from vectorguard.shared.infrastructure.db.models import EmojiPackItem, EmojiSlot

log = logging.getLogger(__name__)

_CATALOG_FILE = pathlib.Path(__file__).parents[2] / "data" / "emoji_packs.json"


async def load_registry(session: AsyncSession) -> None:
    """DB emoji_slots'ni in-memory registry'ga yuklaydi (default ustiga)."""
    rows = (await session.execute(select(EmojiSlot))).scalars().all()
    for r in rows:
        set_slot(r.slot, r.emoji_id, r.fallback)
    log.info("emoji registry loaded: %d slots", slot_count())


async def sync_catalog(session: AsyncSession) -> int:
    """data/emoji_packs.json'dan katalogga YETISHMAYOTGAN (pack, emoji_id)'larni qo'shadi.

    Reconcile (yangi packlar redeploy/emojisync'da import bo'ladi) + dedupe (unique constraint
    buzilmasin). Yangi qo'shilganlar sonini qaytaradi.
    """
    if not _CATALOG_FILE.is_file():
        return 0
    try:
        data = json.loads(_CATALOG_FILE.read_text(encoding="utf-8"))
        existing = set(
            (await session.execute(select(EmojiPackItem.pack, EmojiPackItem.emoji_id))).all()
        )
        seen: set[tuple[str, str]] = set()
        added = 0
        for pack, v in data.items():
            for it in v.get("items", []):
                key = (str(pack)[:48], str(it["emoji_id"])[:24])
                if key in existing or key in seen:
                    continue
                seen.add(key)
                session.add(
                    EmojiPackItem(pack=key[0], emoji_id=key[1], base=(it.get("base") or "")[:16])
                )
                added += 1
        if added:
            await session.commit()
            log.info("emoji catalog: +%d items", added)
        return added
    except Exception:
        await session.rollback()
        log.exception("emoji catalog sync failed")
        return 0


async def seed_emoji(session: AsyncSession) -> None:
    """Startup: katalogni reconcile qiladi + yetishmayotgan slotlarni qo'shadi, so'ng yuklaydi."""
    await sync_catalog(session)
    # Yetishmayotgan default slotlarni qo'shamiz (root-admin tahrirlarini SAQLAB).
    existing = set((await session.execute(select(EmojiSlot.slot))).scalars().all())
    added = 0
    for slot, (cid, fb) in DEFAULT_SLOTS.items():
        if slot not in existing:
            session.add(EmojiSlot(slot=slot, emoji_id=cid, fallback=fb))
            added += 1
    if added:
        await session.commit()
        log.info("emoji slots seeded: +%d", added)
    await load_registry(session)
