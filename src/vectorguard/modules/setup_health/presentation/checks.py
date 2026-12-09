"""check_group: o'qishlar (infrastructure) + qoidalar (application) birlashtiriladi."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.setup_health.application.setup_health import (
    RIGHTS,
    Check,
    build_checks,
    guard_check,
)
from vectorguard.modules.setup_health.infrastructure.setup_health import (
    dm_joins_since,
    member_status_and_flags,
)


async def check_group(bot: Bot, chat_id: int, session: AsyncSession | None = None) -> list[Check]:
    status, flags = await member_status_and_flags(bot, chat_id, [attr for attr, _ in RIGHTS])
    checks = build_checks(status, flags)
    if session is not None:
        since = datetime.now(UTC) - timedelta(days=7)
        checks.append(guard_check(await dm_joins_since(session, chat_id, since)))
    return checks
