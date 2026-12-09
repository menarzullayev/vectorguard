"""Admin konfiguratsiya amallari jurnali (audit C20).

Panel/picker/widget/announce admin amallari ModLog'ga yoziladi (kim, qachon, nima).
Moderatsiya jurnali (ban/mute/warn) allaqachon yoziladi — bu esa SOZLAMA o'zgarishlarini
qamrab oladi. Yozuv xatosi hech qachon asosiy handler'ni yiqitmaydi.
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import ModLog

log = logging.getLogger(__name__)


async def audit_admin(
    session: AsyncSession,
    group_id: int,
    actor_id: int,
    action: str,
    target_id: int | None = None,
    reason: str | None = None,
) -> None:
    """Admin sozlama o'zgarishini ModLog'ga yozadi (action prefiksi: `cfg_`/`member_`/`ann_`)."""
    try:
        session.add(
            ModLog(
                group_id=group_id,
                actor_id=actor_id,
                target_id=target_id,
                action=action,
                reason=(reason[:500] if reason else None),
            )
        )
        await session.commit()
    except Exception:
        log.warning("audit_admin failed group=%s action=%s", group_id, action, exc_info=True)
