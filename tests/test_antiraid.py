"""W4 — Antiraid service + per-guruh antiflood config."""

from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.config import settings
from vectorguard.modules.antiraid.application.antiraid import AntiRaid
from vectorguard.shared.infrastructure.antiflood import AntiFloodMiddleware, FloodConfigCache
from vectorguard.shared.infrastructure.db.models import Group

# ── Antiraid service ──────────────────────────────────────────────────────────


def test_record_join_threshold():
    ar = AntiRaid()
    for _ in range(settings.antiraid_threshold - 1):
        assert ar.record_join(1) is False
    assert ar.record_join(1) is True  # thresholdga yetdi


def test_record_join_isolated_per_chat():
    ar = AntiRaid()
    for _ in range(settings.antiraid_threshold):
        ar.record_join(1)
    assert ar.record_join(2) is False  # boshqa chat — alohida hisob


def test_activate_deactivate():
    ar = AntiRaid()
    assert ar.is_active(1) is False
    ar.activate(1, 10)
    assert ar.is_active(1) is True
    assert 0 < ar.seconds_left(1) <= 600
    ar.deactivate(1)
    assert ar.is_active(1) is False
    assert ar.seconds_left(1) == 0


def test_activate_zero_minutes_expired():
    ar = AntiRaid()
    ar.activate(1, 0)  # 0 daqiqa → darhol o'tgan
    assert ar.is_active(1) is False


# ── Per-guruh antiflood config ────────────────────────────────────────────────


async def test_flood_config_per_group_override(session: AsyncSession):
    session.add(Group(id=-5001, title="T", flood_max=20, flood_action="ban"))
    await session.commit()
    fc = FloodConfigCache(ttl=60)
    fmax, fwin, fmute, faction = await fc.get(session, -5001)
    assert fmax == 20 and faction == "ban"
    assert fwin == settings.flood_window_sec  # window global'ga qaytdi
    assert fmute == settings.flood_mute_min


async def test_flood_config_defaults(session: AsyncSession):
    fc = FloodConfigCache()
    fmax, fwin, fmute, faction = await fc.get(session, -5099)
    assert fmax == settings.flood_max_messages
    assert faction == settings.flood_action


async def test_flood_action_ban(session: AsyncSession, mock_bot: AsyncMock, monkeypatch):
    import types

    session.add(Group(id=-5002, title="T", flood_action="ban"))
    await session.commit()
    mock_bot.id = TEST_BOT_ID

    class _Lim:
        async def hit(self, key, max_hits=None, window_sec=None):
            return False  # flood!

    class _Adm:
        async def is_admin(self, bot, chat, user):
            return False

    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim())
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm())
    from vectorguard.shared.infrastructure.antiflood import flood_config

    flood_config.invalidate(-5002)

    ev = types.SimpleNamespace(
        chat=types.SimpleNamespace(id=-5002, type="supergroup"),
        from_user=types.SimpleNamespace(id=5, is_bot=False, first_name="U", language_code="uz"),
    )
    await AntiFloodMiddleware()._check(ev, mock_bot, session)
    mock_bot.ban_chat_member.assert_awaited_once()  # flood_action=ban
    mock_bot.restrict_chat_member.assert_not_awaited()


# ── Verify regressiyalari (W4) ────────────────────────────────────────────────


async def test_flood_config_failopen_on_db_error(mock_bot: AsyncMock, monkeypatch):
    """MED regressiya: DB xato bersa ham OUTER middleware bloklamaydi (global default)."""
    import types

    mock_bot.id = TEST_BOT_ID

    class _BadSession:
        async def get(self, *a, **k):
            raise RuntimeError("db down")

    class _Lim:
        async def hit(self, key, max_hits=None, window_sec=None):
            return False  # flood!

    class _Adm:
        async def is_admin(self, bot, chat, user):
            return False

    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.flood_limiter", _Lim())
    monkeypatch.setattr("vectorguard.shared.infrastructure.antiflood.admin_cache", _Adm())
    ev = types.SimpleNamespace(
        chat=types.SimpleNamespace(id=-6001, type="supergroup"),
        from_user=types.SimpleNamespace(id=5, is_bot=False, first_name="U", language_code="uz"),
    )
    # crash bo'lmasligi + global default (mute) bilan ishlashi kerak
    await AntiFloodMiddleware()._check(ev, mock_bot, _BadSession())
    mock_bot.restrict_chat_member.assert_awaited_once()  # global default action=mute


async def test_limiter_sweep_evicts_stale():
    """MED regressiya: InMemoryRateLimiter stale kalitlarni tozalaydi (leak yo'q)."""
    import time

    from vectorguard.shared.infrastructure.core.cache import InMemoryRateLimiter

    lim = InMemoryRateLimiter(5, 6)
    for i in range(1000):
        await lim.hit(f"k{i}")
    for k in lim._hits:
        lim._hits[k][:] = [time.monotonic() - 10000]  # hammasini eskirtiramiz
    for _ in range(1000):
        await lim.hit("active")  # 1000-chi chaqiruvda sweep
    assert len(lim._hits) <= 2  # stale tozalandi


def test_antiraid_sweep_evicts_stale():
    """LOW regressiya: AntiRaid stale chat kalitlarini tozalaydi."""
    import time

    ar = AntiRaid()
    for c in range(300):
        ar.record_join(c)
    for c in list(ar._joins):
        ar._joins[c][:] = [time.monotonic() - 10000]
    for _ in range(256):
        ar.record_join(99999)  # 256-chi chaqiruvda sweep
    assert len(ar._joins) <= 2
