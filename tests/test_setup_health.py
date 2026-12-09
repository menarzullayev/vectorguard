"""G2-B: sozlama tekshiruvi — huquqsiz bot, /health, onboarding checklist, eslatma job."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.setup_health.application import setup_health
from vectorguard.modules.setup_health.presentation.checks import check_group
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest

ALL_RIGHTS = {"can_restrict_members": True, "can_delete_messages": True, "can_invite_users": True}


def _bot(status: str = "administrator", **rights: bool) -> AsyncMock:
    bot = AsyncMock()
    bot.id = 42
    bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status=status, **rights))
    bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    return bot


async def test_member_bot_is_critical():
    checks = await check_group(_bot("member"), -1)
    assert setup_health.has_critical(checks)
    assert all(not c.ok for c in checks)


async def test_admin_missing_one_right_is_critical():
    checks = await check_group(
        _bot(can_restrict_members=False, can_delete_messages=True, can_invite_users=True), -1
    )
    bad = [c.key for c in checks if not c.ok]
    assert bad == ["chk_restrict"] and setup_health.has_critical(checks)


async def test_guard_hint_is_not_critical(session: AsyncSession):
    session.add(Group(id=-1, title="g"))
    session.add(
        JoinRequest(
            group_id=-1, bot_id=42, user_id=1, full_name="u", query_id=None, nonce="n", source="dm"
        )
    )
    await session.commit()

    checks = await check_group(_bot(**ALL_RIGHTS), -1, session)

    guard = next(c for c in checks if c.key == "chk_guard")
    assert not guard.ok and not guard.critical
    assert not setup_health.has_critical(checks)


async def test_render_marks_and_fix_link():
    checks = await check_group(_bot("member"), -1)
    text = setup_health.render(checks, "uz", "<G>", "https://t.me/x?startgroup=fix")
    assert "❌" in text and "&lt;G&gt;" in text and "startgroup=fix" in text
    ok = await check_group(_bot(**ALL_RIGHTS), -1)
    assert "✅" in setup_health.render(ok, "uz", "G") and "❌" not in setup_health.render(
        ok, "uz", "G"
    )


async def test_onboarding_dm_contains_checklist():
    from vectorguard.modules.membership.presentation.handlers import _notify_setup

    bot = _bot("member")
    await _notify_setup(bot, -1, "G", 7, "uz", admin=False)

    dm = bot.send_message.await_args_list[0]
    assert dm.args[0] == 7 and "❌" in dm.args[1]


async def test_onboarding_falls_back_to_group_hint_with_checklist():
    from vectorguard.modules.membership.presentation.handlers import _notify_setup

    bot = _bot("member")
    bot.send_message.side_effect = [RuntimeError("bot can't initiate conversation"), None]
    await _notify_setup(bot, -1, "G", 7, "uz", admin=False)

    hint = bot.send_message.await_args_list[1]
    assert hint.args[0] == -1 and "❌" in hint.args[1]


async def test_setup_reminder_job_throttled(session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    from vectorguard.runtime import jobs as app_mod

    @asynccontextmanager
    async def _ctx():
        yield session

    sent: list[int] = []

    async def _send(uid: int, text: str) -> bool:
        sent.append(uid)
        return True

    monkeypatch.setattr(app_mod, "async_session_factory", _ctx)
    monkeypatch.setattr(app_mod, "all_bots", lambda: [_bot("member")])
    monkeypatch.setattr(app_mod, "_send_to_owner", _send)
    session.add(Group(id=-5, title="new", owner_user_id=9, bot_present=True))
    session.add(
        Group(
            id=-6,
            title="old",
            owner_user_id=9,
            bot_present=True,
            created_at=datetime.now(UTC) - timedelta(days=30),
        )
    )
    await session.commit()

    await app_mod._setup_reminder_job()
    await app_mod._setup_reminder_job()  # 72 soat o'tmagan — takror yo'q

    assert sent == [9]  # faqat yangi guruh, bir marta
