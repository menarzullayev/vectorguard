"""Per-guruh anti-reklama sozlamalari kesh (TTL) — presentation va API umumiy foydalanadi."""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.antiad.domain import antiad as engine
from vectorguard.shared.application.growth import branding_enabled
from vectorguard.shared.infrastructure.db.models import Group, SpamSample


class AntiAdConfig:
    def __init__(
        self,
        enabled: bool,
        action: str,
        threshold: int,
        grace: int,
        model: engine.AdModel | None,
        branding: bool = True,
    ) -> None:
        self.enabled = enabled
        self.branding = branding
        self.action = action
        self.threshold = threshold
        self.grace = grace
        self.model = model


class AntiAdCache:
    """Per-guruh sozlama + o'rgatilgan model (TTL kesh — har xabarda DB/train qilmaslik)."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[AntiAdConfig, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> AntiAdConfig:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        group = await session.get(Group, chat_id)
        enabled = bool(group and group.antiad_enabled)
        model = None
        if enabled:
            # Guruh namunalari + global (group_id IS NULL) namunalar.
            rows = (
                await session.execute(
                    select(SpamSample.text, SpamSample.is_spam).where(
                        (SpamSample.group_id == chat_id) | (SpamSample.group_id.is_(None))
                    )
                )
            ).all()
            model = engine.train([(txt, bool(sp)) for txt, sp in rows])
        cfg = AntiAdConfig(
            enabled,
            (group.antiad_action if group and group.antiad_action else "warn"),
            (
                group.antiad_threshold
                if group and group.antiad_threshold is not None
                else engine.DEFAULT_THRESHOLD
            ),
            (
                group.antiad_grace_sec
                if group and group.antiad_grace_sec is not None
                else engine.DEFAULT_GRACE_SEC
            ),
            model,
            branding_enabled(group),
        )
        self._cache[chat_id] = (cfg, now + self._ttl)
        return cfg

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


antiad_cache = AntiAdCache()
