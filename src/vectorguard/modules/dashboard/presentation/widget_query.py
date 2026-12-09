"""Dashboard widget queries: refresh, preset, toggle and language, answered to the admin's widget.

Moved from shared/application/widgets.py (0007 L3): the handler clears the antiad cache after a
change, so it belongs to the feature, not to shared code.
"""

import logging
from typing import Any

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.application.widgets import _state_json
from vectorguard.shared.domain.widgets import TOGGLE_ATTR
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.infrastructure.widgets import AnswerWidgetQuery
from vectorguard.shared.presentation.widgets import _build_state

log = logging.getLogger(__name__)


async def handle_widget_query(bot: Bot, wq: dict[str, Any], session: AsyncSession) -> None:
    """widget_query: r:GID (refresh/almashish) · p:LVL:GID · t:FIELD:GID · l:LANG:GID.
    Har amalda target gid uchun admin tekshiriladi. 15s ichida javob."""
    from vectorguard.i18n import SUPPORTED
    from vectorguard.modules.antiad.infrastructure.antiad_cache import antiad_cache
    from vectorguard.shared.application.presets import PRESETS
    from vectorguard.shared.presentation.presets import apply_preset

    qid = wq.get("id")
    data = str(wq.get("data") or "")
    uid = (wq.get("from") or {}).get("id")

    async def _answer(payload: str) -> None:
        if qid:
            try:
                await bot(AnswerWidgetQuery(widget_query_id=qid, data=payload))
            except Exception:
                log.warning("answerWidgetQuery failed qid=%s", qid)

    parts = data.split(":")
    op = parts[0] if parts else ""
    gid: int | None = None
    arg: str | None = None
    if op == "r" and len(parts) >= 2 and parts[1].lstrip("-").isdigit():
        gid = int(parts[1])
    elif op in ("p", "t", "l") and len(parts) >= 3 and parts[2].lstrip("-").isdigit():
        arg, gid = parts[1], int(parts[2])

    if gid is None or uid is None:
        await _answer("{}")
        return

    try:
        member = await bot.get_chat_member(gid, uid)
        is_admin = member.status in ("administrator", "creator")
    except Exception:
        is_admin = False
    if not is_admin:
        await _answer("{}")
        return

    group = await session.get(Group, gid)
    if group is None:
        await _answer("{}")
        return

    changed = False
    if op == "p" and arg in PRESETS:
        apply_preset(group, arg)
        changed = True
    elif op == "t" and arg in TOGGLE_ATTR:
        attr = TOGGLE_ATTR[arg]
        setattr(group, attr, not bool(getattr(group, attr)))
        changed = True
    elif op == "l" and arg in SUPPORTED:
        group.language = arg
        changed = True

    if changed:
        await session.commit()
        antiad_cache.invalidate(gid)

    await _answer(_state_json(await _build_state(session, group, bot, uid)))
