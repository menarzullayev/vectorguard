"""Per-guruh filtr sozlamalari kesh (TTL) — presentation va API umumiy foydalanadi."""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.filters.application.blocklist import BlockItem, compile_item
from vectorguard.shared.infrastructure.db.models import BlacklistWord, Group, KeywordFilter, Note


class FilterConfig:
    def __init__(
        self,
        block_items: list[BlockItem],
        filter_links: bool,
        notes: dict[str, str],
        blocklist_action: str,
        keyword_filters: list[tuple[BlockItem, str]],
    ) -> None:
        self.block_items = block_items
        self.filter_links = filter_links
        self.notes = notes
        self.blocklist_action = blocklist_action
        self.keyword_filters = keyword_filters  # (compiled item, reply) — W5


class FilterCache:
    """Guruh filtr sozlamalari — TTL kesh (har xabarda DB so'rovini oldini oladi)."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[FilterConfig, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> FilterConfig:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        group = await session.get(Group, chat_id)
        rows = (
            (await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == chat_id)))
            .scalars()
            .all()
        )
        block_items = [compile_item(r.word, r.match_mode, r.action, r.reason) for r in rows]
        notes = dict(
            (
                await session.execute(
                    select(Note.trigger, Note.content).where(Note.group_id == chat_id)
                )
            ).all()
        )
        frows = (
            (await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == chat_id)))
            .scalars()
            .all()
        )
        keyword_filters = [
            (compile_item(fr.keyword, fr.match_mode, None, None), fr.reply) for fr in frows
        ]
        cfg = FilterConfig(
            block_items,
            group.filter_links if group else False,
            notes,
            group.blocklist_action if group and group.blocklist_action else "delete",
            keyword_filters,
        )
        self._cache[chat_id] = (cfg, now + self._ttl)
        return cfg

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


filter_cache = FilterCache()
