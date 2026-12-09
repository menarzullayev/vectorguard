"""W6 growth: DB o'qish/yozish (manba, kogorta, referral mukofoti, premium kredit)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.domain.growth import (
    ACTIVE_WINDOW_DAYS,
    NEW_GROUP_WINDOW,
    REFERRAL_MIN_MEMBERS,
    RETAIN_DAYS,
    Cohort,
    parse_ref,
)
from vectorguard.shared.domain.time import as_utc
from vectorguard.shared.infrastructure.db.models import Group, User, UserActivity

log = logging.getLogger(__name__)


async def record_source(
    session: AsyncSession, group: Group, payload: str | None, adder_id: int | None
) -> bool:
    """Bot qo'shilgandagi `/start <payload>`dan manba va referrer'ni yozadi.

    Faqat birinchi marta (source_ref bo'sh) va guruh yangi bo'lsa. O'zini o'zi tavsiya
    qilish (referrer == qo'shgan odam) hisobga olinmaydi. True = yozildi.
    """
    ref, referrer = parse_ref(payload)
    if ref is None or group.source_ref is not None:
        return False
    created = as_utc(group.created_at) or datetime.now(UTC)
    if datetime.now(UTC) - created > NEW_GROUP_WINDOW:
        return False
    group.source_ref = ref
    if referrer is not None and referrer != adder_id:
        group.referred_by = referrer
    await session.commit()
    log.info("group source group=%s ref=%s referrer=%s", group.id, ref, group.referred_by)
    return True


async def _active_groups(session: AsyncSession, since: datetime) -> set[int]:
    rows = await session.execute(
        select(UserActivity.group_id)
        .where(UserActivity.day >= since.date(), UserActivity.group_id != 0)
        .distinct()
    )
    return {int(g) for (g,) in rows.all()}


async def cohort_report(
    session: AsyncSession, exclude_owners: set[int] | None = None
) -> list[Cohort]:
    """Manba (ref) bo'yicha: qo'shilgan / hali bor / ushlab qolingan guruhlar."""
    now = datetime.now(UTC)
    active = await _active_groups(session, now - timedelta(days=ACTIVE_WINDOW_DAYS))
    rows = (await session.execute(select(Group))).scalars().all()
    out: dict[str, Cohort] = {}
    for g in rows:
        if exclude_owners and g.owner_user_id in exclude_owners:
            continue
        c = out.setdefault(g.source_ref or "organic", Cohort(g.source_ref or "organic"))
        c.added += 1
        c.present += int(bool(g.bot_present))
        created = as_utc(g.created_at)
        if created is not None and now - created >= timedelta(days=RETAIN_DAYS):
            c.eligible += 1
            if g.bot_present and g.id in active:
                c.retained += 1
    return sorted(out.values(), key=lambda c: (-c.retained, -c.added, c.ref))


def _grant_premium(group: Group, days: int) -> None:
    now = datetime.now(UTC)
    until = as_utc(group.tier_until) if group.tier == "premium" else None
    base = until if until is not None and until > now else now
    group.tier = "premium"
    group.tier_until = base + timedelta(days=days)


async def grant_referral_reward(session: AsyncSession, referrer_id: int, days: int) -> int:
    """Referrer'ning hali bot bor guruhlariga +days Premium; guruhi yo'q bo'lsa — kredit.

    Qaytaradi: nechta guruhga qo'llandi (0 = kredit sifatida saqlandi).
    """
    groups = (
        (
            await session.execute(
                select(Group).where(Group.owner_user_id == referrer_id, Group.bot_present.is_(True))
            )
        )
        .scalars()
        .all()
    )
    for g in groups:
        _grant_premium(g, days)
    if not groups:
        user = await session.get(User, referrer_id)
        if user is None:
            user = User(id=referrer_id)
            session.add(user)
        user.premium_credit_days = (user.premium_credit_days or 0) + days
    await session.commit()
    return len(groups)


async def apply_premium_credit(session: AsyncSession, owner_id: int, group: Group) -> int:
    """Egada saqlangan referal kunlari bo'lsa — yangi qo'shilgan guruhiga qo'llaydi."""
    user = await session.get(User, owner_id)
    days = user.premium_credit_days if user is not None else 0
    if not days:
        return 0
    _grant_premium(group, days)
    # reason: user loaded in this transaction; it exists
    user.premium_credit_days = 0  # type: ignore[union-attr]
    await session.commit()
    return days


async def due_referrals(session: AsyncSession) -> list[Group]:
    """Mukofot shartlari bajarilgan, hali mukofotlanmagan tavsiya qilingan guruhlar."""
    now = datetime.now(UTC)
    active = await _active_groups(session, now - timedelta(days=ACTIVE_WINDOW_DAYS))
    rows = (
        (
            await session.execute(
                select(Group).where(
                    Group.referred_by.is_not(None),
                    Group.referral_rewarded.is_(False),
                    Group.bot_present.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    due = []
    for g in rows:
        created = as_utc(g.created_at)
        if (
            created is not None
            and now - created >= timedelta(days=RETAIN_DAYS)
            and (g.member_count or 0) >= REFERRAL_MIN_MEMBERS
            and g.id in active
        ):
            due.append(g)
    return due


async def referral_count(session: AsyncSession, referrer_id: int) -> tuple[int, int]:
    """(tavsiya qilingan guruhlar, mukofotlanganlari)."""
    total = await session.scalar(
        select(func.count()).select_from(Group).where(Group.referred_by == referrer_id)
    )
    rewarded = await session.scalar(
        select(func.count())
        .select_from(Group)
        .where(Group.referred_by == referrer_id, Group.referral_rewarded.is_(True))
    )
    return int(total or 0), int(rewarded or 0)
