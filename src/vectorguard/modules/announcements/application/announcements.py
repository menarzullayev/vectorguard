"""Jadvalli e'lonlar — qoidalar (limit, interval, keyingi yuborish vaqti). Pure, DB yo'q.

DB o'qish/yozish: modules/announcements/infrastructure/announcements.py.
Qo'shish (limit + yozish): modules/announcements/presentation/add.py.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

MAX_PER_GROUP = 10
MIN_INTERVAL_H = 1
MAX_INTERVAL_H = 24 * 30  # 30 kun
MAX_TEXT = 3000


def clamp_interval(hours: int) -> int:
    return max(MIN_INTERVAL_H, min(MAX_INTERVAL_H, hours))


def accepts_new(count: int) -> bool:
    """Guruhda yana e'lon qo'shish mumkinmi (count — hozirgi soni)."""
    return count < MAX_PER_GROUP


def next_run(interval_hours: int, now: datetime | None = None) -> datetime:
    """Keyingi yuborish vaqti: now + interval (1..720 soat oralig'ida)."""
    now = now or datetime.now(UTC)
    return now + timedelta(hours=clamp_interval(interval_hours))


def stored_text(text: str) -> str:
    return text[:MAX_TEXT]
