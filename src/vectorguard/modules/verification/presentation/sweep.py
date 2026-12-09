"""Tasdiqlash timeout sweep: muddati o'tgan so'rovlarni rad etadi (birlashtiriladi)."""

from __future__ import annotations

import contextlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.verification.application.verification import effective_timeout_min
from vectorguard.modules.verification.infrastructure.verification import decline_join
from vectorguard.shared.infrastructure.core.metrics import join_requests_total, kicks_total
from vectorguard.shared.infrastructure.core.registry import get_bot
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest
from vectorguard.shared.infrastructure.member_actions import kick_member

log = logging.getLogger(__name__)


async def timeout_sweep(session: AsyncSession) -> int:
    """Guruh timeout'idan (effective_timeout_min) oshgan pending so'rovlarni rad etadi."""
    from vectorguard.shared.domain.time import as_utc

    now = datetime.now(UTC)
    rows = (
        await session.execute(
            select(JoinRequest, Group)
            .outerjoin(Group, Group.id == JoinRequest.group_id)
            .where(
                JoinRequest.status == "pending",
                JoinRequest.created_at < now - timedelta(minutes=1),
            )
        )
    ).all()
    expired = [
        req
        for req, group in rows
        if (created := as_utc(req.created_at)) is not None
        and now - created >= timedelta(minutes=effective_timeout_min(group))
    ]

    kicked = 0
    for req in expired:
        # Edge case: foydalanuvchi shu guruhda BOSHQA join request'da allaqachon
        # approved (slider o'tgan) bo'lsa — kick qilmaymiz (u haqli a'zo).
        approved = await session.execute(
            select(JoinRequest.id).where(
                JoinRequest.group_id == req.group_id,
                JoinRequest.user_id == req.user_id,
                JoinRequest.status == "approved",
            )
        )
        if approved.first() is not None:
            req.status = "timeout"
            req.resolved_at = datetime.now(UTC)
            continue

        await decline_join(req.bot_id, req.group_id, req.user_id)
        # Query oqimida Telegram 10s javobsiz so'rovni default approve qilgan bo'lishi
        # mumkin → kick. DM oqimida foydalanuvchi guruhga kirmagan, kick kerak emas.
        if req.source != "dm":
            await kick_member(req.bot_id, req.group_id, req.user_id)
        if req.source == "open" and req.captcha_msg_id:
            b = get_bot(req.bot_id)
            if b is not None:
                with contextlib.suppress(Exception):
                    await b.delete_message(req.group_id, req.captcha_msg_id)
        req.status = "timeout"
        req.resolved_at = datetime.now(UTC)
        kicked += 1

        kicks_total.inc()
        join_requests_total.labels(result="timeout").inc()
        log.info("Timeout kick: user=%s group=%s bot=%s", req.user_id, req.group_id, req.bot_id)

    if expired:
        await session.commit()

    return kicked
