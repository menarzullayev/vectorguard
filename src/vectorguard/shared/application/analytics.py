"""Analytics — kengaytirilgan guruh statistikasi (DB'dan hisoblanadi).

Captcha konversiya, bloklangan bot qiymati, a'zolar dinamikasi (7 kun), moderatsiya
harakatlari. /stats+, panel va haftalik digest shu funksiyani ishlatadi.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import JoinRequest, ModLog


async def extended_stats(session: AsyncSession, group_id: int) -> dict[str, int]:
    """get_group_stats + konversiya/o'rtacha slide/bot qiymati/7 kun/mod harakatlar."""
    base = await get_group_stats(session, group_id)
    total = base["total"]
    resolved = total - base["pending"] - base["queued"]
    conversion = round(100 * base["approved"] / resolved) if resolved else 0
    bots_stopped = base["declined"] + base["timeout"]

    avg_slide = await session.scalar(
        select(func.avg(JoinRequest.slide_ms)).where(
            JoinRequest.group_id == group_id, JoinRequest.slide_ms.is_not(None)
        )
    )
    cutoff = datetime.now(UTC) - timedelta(days=7)
    joins_7d = await session.scalar(
        select(func.count())
        .select_from(JoinRequest)
        .where(
            JoinRequest.group_id == group_id,
            JoinRequest.status == "approved",
            JoinRequest.created_at >= cutoff,
        )
    )

    # Voronka: WebApp'ni ochganlar (opened_at) va DM fallback orqali kelganlar.
    opened = await session.scalar(
        select(func.count())
        .select_from(JoinRequest)
        .where(JoinRequest.group_id == group_id, JoinRequest.opened_at.is_not(None))
    )
    via_dm = await session.scalar(
        select(func.count())
        .select_from(JoinRequest)
        .where(JoinRequest.group_id == group_id, JoinRequest.source == "dm")
    )

    mod: dict[str, int] = {}
    rows = await session.execute(
        select(ModLog.action, func.count())
        .where(ModLog.group_id == group_id)
        .group_by(ModLog.action)
    )
    for action, cnt in rows.all():
        mod[action] = cnt

    return {
        **base,
        "conversion": conversion,
        "bots_stopped": bots_stopped,
        "avg_slide": round(avg_slide) if avg_slide else 0,
        "joins_7d": joins_7d or 0,
        "bans": mod.get("ban", 0) + mod.get("tban", 0),
        "mutes": mod.get("mute", 0) + mod.get("tmute", 0),
        "kicks": mod.get("kick", 0),
        "warns": mod.get("warn", 0) + mod.get("autowarn", 0),
        "opened": opened or 0,
        "via_dm": via_dm or 0,
        "floods": sum(v for k, v in mod.items() if k.startswith("flood_")),
        "ads": sum(v for k, v in mod.items() if k.startswith("ad_")),
    }


async def get_group_stats(session: AsyncSession, group_id: int) -> dict[str, int]:
    result = await session.execute(
        select(JoinRequest.status, func.count().label("cnt"))
        .where(JoinRequest.group_id == group_id)
        .group_by(JoinRequest.status)
    )
    stats = {row.status: row.cnt for row in result.all()}
    # handoff — DM so'rovi guruh captcha'siga o'tgan; natija o'sha "open" qatorida sanaladi.
    stats.pop("handoff", None)
    return {
        "total": sum(stats.values()),
        "approved": stats.get("approved", 0),
        "declined": stats.get("declined", 0),
        "timeout": stats.get("timeout", 0),
        "pending": stats.get("pending", 0),
        "queued": stats.get("queued", 0),
    }
