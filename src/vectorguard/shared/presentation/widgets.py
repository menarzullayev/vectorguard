"""W9 dashboard: holatni yig'ib (infrastructure + application) xabar yuborish (presentation)."""

from __future__ import annotations

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.application.widgets import _html_from_state, _state, _state_json
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.infrastructure.widgets import (
    SendWidget,
    _admin_group_list,
    _daily_7d,
    _member_count,
    _recent_events,
)


async def _build_state(
    session: AsyncSession, group: Group, bot: Bot, uid: int
) -> dict[str, object]:
    from vectorguard.shared.infrastructure.analytics import extended_stats

    stats = await extended_stats(session, group_id=group.id)
    daily = await _daily_7d(session, group.id)
    mc = await _member_count(bot, group.id)
    gl = await _admin_group_list(session, bot, uid)
    events = await _recent_events(session, group.id)
    state = _state(group, stats, daily, mc, gl, events)
    # Javob <=1024 bayt — bosqichma-bosqich qisqartirish (ev → gl → title).
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["ev"] = events[:3]
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["gl"] = gl[:4]
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["ti"] = str(state["ti"])[:16]
        state["gl"] = []
        state["ev"] = events[:2]
    return state


async def send_dashboard(bot: Bot, chat_id: int, group: Group, session: AsyncSession) -> int | None:
    state = await _build_state(session, group, bot, chat_id)
    msg = await bot(SendWidget(chat_id=chat_id, html=_html_from_state(state), allow_queries=True))
    return getattr(msg, "message_id", None)
