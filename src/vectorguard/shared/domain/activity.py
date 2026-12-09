"""Faollik qoidalari (pure): qaysi turlar faol hisoblanadi, bugungi kun."""

from __future__ import annotations

from datetime import UTC, date, datetime

ACTIVE_KINDS = (
    "join",
    "webapp",
    "verified",
    "command",
    "button",
    "private",
    "inline",
    "setup",
    "guest",
)
REACH_KIND = "seen"


def today() -> date:
    return datetime.now(UTC).date()
