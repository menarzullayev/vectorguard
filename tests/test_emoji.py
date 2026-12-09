"""Custom emoji tizimi — ce()/registry, seed (katalog+slot), ROOT gate."""

from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.modules.emoji_admin.presentation.handlers import _is_root
from vectorguard.shared.domain import emoji as emoji
from vectorguard.shared.domain.emoji import DEFAULT_SLOTS, ce, icon, set_slot
from vectorguard.shared.infrastructure.db.models import EmojiPackItem, EmojiSlot
from vectorguard.shared.infrastructure.emoji import seed_emoji


@pytest.fixture(autouse=True)
def _isolate_registry() -> Iterator[None]:
    # _REGISTRY is process-global; seed/set_slot leak into other tests (pytest-randomly exposed it).
    saved = dict(emoji._REGISTRY)
    yield
    emoji._REGISTRY.clear()
    emoji._REGISTRY.update(saved)


def test_ce_produces_custom_entity():
    out = ce("shield", use_custom=True)
    assert '<tg-emoji emoji-id="5895483165182529286">' in out and "🛡" in out
    # o'chirilgan bo'lsa — oddiy fallback
    assert ce("shield", use_custom=False) == "🛡"


def test_ce_unknown_slot():
    assert ce("nonexistent_slot_xyz", use_custom=True) == "nonexistent_slot_xyz"


def test_icon_returns_id():
    assert icon("gem") == DEFAULT_SLOTS["gem"][0]


def test_set_slot_updates_registry():
    set_slot("__testslot__", "999888", "🧪")
    assert 'emoji-id="999888"' in ce("__testslot__", use_custom=True)


async def test_seed_populates_catalog_and_slots(session: AsyncSession):
    await seed_emoji(session)
    items = await session.scalar(select(func.count()).select_from(EmojiPackItem))
    slots = await session.scalar(select(func.count()).select_from(EmojiSlot))
    assert items and items > 1500  # 4 pack ~1829
    assert slots == len(DEFAULT_SLOTS)  # barcha default slotlar
    # takroriy seed dublikat qo'shmaydi
    await seed_emoji(session)
    items2 = await session.scalar(select(func.count()).select_from(EmojiPackItem))
    assert items2 == items


async def test_seed_adds_missing_default_slot(session: AsyncSession):
    # 1 ta slotni oldindan qo'yamiz → seed faqat YETISHMAYOTGANLARINI qo'shadi
    session.add(EmojiSlot(slot="shield", emoji_id="CUSTOM", fallback="🛡"))
    await session.commit()
    await seed_emoji(session)
    row = await session.get(EmojiSlot, "shield")
    assert row is not None and row.emoji_id == "CUSTOM"  # mavjud tahrir SAQLANDI
    assert await session.get(EmojiSlot, "star") is not None  # yetishmagani qo'shildi


def test_root_gate():
    root = SimpleNamespace(from_user=SimpleNamespace(id=next(iter(settings.root_admins))))
    other = SimpleNamespace(from_user=SimpleNamespace(id=999999999))
    none = SimpleNamespace(from_user=None)
    assert _is_root(root) is True
    assert _is_root(other) is False
    assert _is_root(none) is False


def test_root_admins_config():
    assert 1808327630 in settings.root_admins and 1396503733 in settings.root_admins


def test_emoji_map_covers_slots():
    m = emoji.emoji_map()
    for slot in ("shield", "lock", "star", "gem", "flag_uz", "robot", "chartup"):
        assert slot in m and "tg-emoji" in m[slot]
