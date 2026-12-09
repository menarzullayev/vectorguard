"""W4 — Antiraid: qisqa oynada ko'p qo'shilish so'rovi → yangilarni avtomatik rad et.

Holat in-memory (restart'da tozalanadi — raid odatda daqiqalar ichida o'tadi).
manual `/antiraid` yoki auto (Group.antiraid_auto) faollashtiradi.
"""

from __future__ import annotations

import time

from vectorguard.config import settings


class AntiRaid:
    def __init__(self) -> None:
        self._joins: dict[int, list[float]] = {}  # chat_id → join timestamplari
        self._active_until: dict[int, float] = {}  # chat_id → monotonic deadline
        self._calls = 0

    def _sweep(self, now: float) -> None:
        # Uzoq vaqt join bo'lmagan chat kalitlari abadiy qolmasin (memory leak).
        cutoff = now - settings.antiraid_window_sec
        stale = [
            c
            for c, b in self._joins.items()
            if (not b or b[-1] <= cutoff) and not self.is_active(c)
        ]
        for c in stale:
            self._joins.pop(c, None)

    def is_active(self, chat_id: int) -> bool:
        until = self._active_until.get(chat_id)
        if until is None:
            return False
        if until <= time.monotonic():
            self._active_until.pop(chat_id, None)
            return False
        return True

    def activate(self, chat_id: int, minutes: int | None = None) -> None:
        mins = minutes if minutes is not None else settings.antiraid_cooldown_min
        self._active_until[chat_id] = time.monotonic() + mins * 60

    def deactivate(self, chat_id: int) -> None:
        self._active_until.pop(chat_id, None)
        self._joins.pop(chat_id, None)

    def record_join(self, chat_id: int) -> bool:
        """Join qayd etadi; oynadagi soni thresholdga yetsa True (raid aniqlandi)."""
        now = time.monotonic()
        self._calls += 1
        if self._calls % 256 == 0:
            self._sweep(now)
        bucket = self._joins.setdefault(chat_id, [])
        cutoff = now - settings.antiraid_window_sec
        bucket[:] = [t for t in bucket if t > cutoff]
        bucket.append(now)
        return len(bucket) >= settings.antiraid_threshold

    def seconds_left(self, chat_id: int) -> int:
        until = self._active_until.get(chat_id)
        return max(0, int(until - time.monotonic())) if until else 0


antiraid = AntiRaid()
