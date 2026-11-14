"""Audit C20 — admin config amallari ModLog'ga yoziladi."""

from __future__ import annotations

from sqlalchemy import select

from vectorguard.db.models import ModLog
from vectorguard.services.audit import audit_admin


async def _rows(session) -> list[ModLog]:  # type: ignore[no-untyped-def]
    return list((await session.execute(select(ModLog))).scalars().all())


async def test_audit_writes_modlog_row(session) -> None:  # type: ignore[no-untyped-def]
    assert await _rows(session) == []  # guard'siz — hech narsa yo'q (negative baseline)
    await audit_admin(session, group_id=-100, actor_id=777, action="cfg_preset", reason="strict")
    rows = await _rows(session)
    assert len(rows) == 1
    r = rows[0]
    assert r.group_id == -100
    assert r.actor_id == 777
    assert r.action == "cfg_preset"
    assert r.reason == "strict"


async def test_audit_member_target(session) -> None:  # type: ignore[no-untyped-def]
    await audit_admin(session, -100, 777, "member_ban", target_id=555)
    r = (await _rows(session))[0]
    assert r.action == "member_ban"
    assert r.target_id == 555


async def test_audit_truncates_reason(session) -> None:  # type: ignore[no-untyped-def]
    await audit_admin(session, -100, 777, "cfg_welcome", reason="x" * 2000)
    r = (await _rows(session))[0]
    assert r.reason is not None and len(r.reason) == 500  # String(500) ustunga mos


async def test_audit_never_raises(session) -> None:  # type: ignore[no-untyped-def]
    # Yozuv muvaffaqiyatsiz bo'lsa ham handler yiqilmasin (xato yutiladi).
    await session.close()  # buzilgan sessiya
    await audit_admin(session, -100, 777, "cfg_preset")  # istisno ko'tarmasligi kerak
