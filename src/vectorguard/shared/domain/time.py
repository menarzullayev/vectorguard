"""Vaqt yordamchisi (pure)."""

from __future__ import annotations

from datetime import UTC, datetime


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite DateTime(timezone=True) tzinfo'ni yo'qotadi → UTC-aware qilib qaytaramiz
    (aks holda naive vs aware taqqoslash TypeError beradi)."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
