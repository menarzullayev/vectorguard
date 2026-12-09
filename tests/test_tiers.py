"""W8 — Tier logic + limit enforcement + Stars payment grant."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.application import tiers
from vectorguard.shared.application.tiers import effective_tier, limit_for
from vectorguard.shared.presentation.tiers import at_limit
from vectorguard.shared.infrastructure.db.models import Group, Lock

# ── effective_tier ────────────────────────────────────────────────────────────


def test_effective_tier_free():
    assert effective_tier(None) == "free"
    assert effective_tier(Group(id=1, title="x")) == "free"


def test_effective_tier_active():
    g = Group(id=1, title="x", tier="core", tier_until=datetime.now(UTC) + timedelta(days=5))
    assert effective_tier(g) == "core"


def test_effective_tier_expired():
    g = Group(id=1, title="x", tier="premium", tier_until=datetime.now(UTC) - timedelta(days=1))
    assert effective_tier(g) == "free"  # muddati o'tgan → free


def test_limit_free_lt_core():
    assert limit_for("free", "blocklist") < limit_for("core", "blocklist")
    assert limit_for("core", "blocklist") < limit_for("premium", "blocklist")


# ── at_limit ──────────────────────────────────────────────────────────────────


async def test_at_limit(session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(tiers.TIER_LIMITS["free"], "locks", 2)
    g = Group(id=-9000, title="G")  # free
    session.add(g)
    session.add(Lock(group_id=-9000, lock_type="url"))
    await session.commit()
    assert await at_limit(session, g, -9000, "locks") is False  # 1 < 2
    session.add(Lock(group_id=-9000, lock_type="forward"))
    await session.commit()
    assert await at_limit(session, g, -9000, "locks") is True  # 2 >= 2


async def test_at_limit_core_higher(session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(tiers.TIER_LIMITS["free"], "locks", 1)
    monkeypatch.setitem(tiers.TIER_LIMITS["core"], "locks", 5)
    g = Group(id=-9010, title="G", tier="core", tier_until=datetime.now(UTC) + timedelta(days=5))
    session.add(g)
    session.add(Lock(group_id=-9010, lock_type="url"))
    await session.commit()
    # free bo'lsa 1>=1 True bo'lardi; core tarifi 5 → hali limitda emas
    assert await at_limit(session, g, -9010, "locks") is False


# ── Stars payment grant ───────────────────────────────────────────────────────


async def test_on_paid_grants_tier(session: AsyncSession):
    from vectorguard.modules.monetize.presentation.handlers import on_paid

    g = Group(id=-9001, title="G")
    session.add(g)
    await session.commit()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-9001, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        successful_payment=SimpleNamespace(invoice_payload="core:-9001", total_amount=250),
        answer=AsyncMock(),
    )
    await on_paid(msg, session)
    g2 = await session.get(Group, -9001)
    assert g2 is not None and g2.tier == "core"
    assert g2.tier_until is not None and g2.tier_until > datetime.now(UTC)
    assert effective_tier(g2) == "core"


async def test_on_paid_ignores_bad_tier(session: AsyncSession):
    from vectorguard.modules.monetize.presentation.handlers import on_paid

    g = Group(id=-9002, title="G")
    session.add(g)
    await session.commit()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-9002, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        successful_payment=SimpleNamespace(invoice_payload="hacker:-9002", total_amount=250),
        answer=AsyncMock(),
    )
    await on_paid(msg, session)
    g2 = await session.get(Group, -9002)
    assert g2 is not None and g2.tier == "free"  # noma'lum tier → e'tiborsiz


async def test_on_paid_dedupe_and_ledger(session: AsyncSession):
    """Bir xil charge_id qayta kelsa — 2x tarif bermaydi + bitta ledger yozuvi."""
    from sqlalchemy import select

    from vectorguard.modules.monetize.presentation.handlers import on_paid
    from vectorguard.shared.infrastructure.db.models import Payment

    session.add(Group(id=-9010, title="G"))
    await session.commit()

    def mk():
        return SimpleNamespace(
            chat=SimpleNamespace(id=-9010, type="supergroup", title="G"),
            from_user=SimpleNamespace(id=7, language_code="en"),
            successful_payment=SimpleNamespace(
                invoice_payload="core:-9010",
                total_amount=250,
                telegram_payment_charge_id="CHG1",
            ),
            answer=AsyncMock(),
        )

    await on_paid(mk(), session)
    until1 = (await session.get(Group, -9010)).tier_until
    pays = (
        (await session.execute(select(Payment).where(Payment.charge_id == "CHG1"))).scalars().all()
    )
    assert len(pays) == 1 and pays[0].amount_stars == 250 and pays[0].tier == "core"

    await on_paid(mk(), session)  # AYNAN shu charge — dedupe
    assert (await session.get(Group, -9010)).tier_until == until1  # 2x uzaytirilmadi
    pays2 = (
        (await session.execute(select(Payment).where(Payment.charge_id == "CHG1"))).scalars().all()
    )
    assert len(pays2) == 1  # ikkinchi ledger yozuvi yo'q


async def test_on_paid_core_does_not_downgrade_active_premium(session: AsyncSession):
    """Faol PREMIUM ustiga CORE to'lansa — tarif pasaymaydi, muddat uzayadi."""
    from vectorguard.modules.monetize.presentation.handlers import on_paid

    session.add(
        Group(
            id=-9011, title="G", tier="premium", tier_until=datetime.now(UTC) + timedelta(days=10)
        )
    )
    await session.commit()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-9011, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=7, language_code="en"),
        successful_payment=SimpleNamespace(
            invoice_payload="core:-9011",
            total_amount=250,
            telegram_payment_charge_id="CHG2",
        ),
        answer=AsyncMock(),
    )
    from vectorguard.shared.application.tiers import as_utc

    await on_paid(msg, session)
    g2 = await session.get(Group, -9011)
    assert g2.tier == "premium"  # PASAYMADI
    assert as_utc(g2.tier_until) > datetime.now(UTC) + timedelta(days=30)  # muddat uzaydi


# ── Verify regressiyalari (W8) ────────────────────────────────────────────────


async def test_effective_tier_sqlite_naive_no_crash(session: AsyncSession):
    """HIGH regressiya: SQLite DateTime(tz) NAIVE yuklaydi → effective_tier crash bo'lmasin."""
    g = Group(id=-9500, title="G", tier="core", tier_until=datetime.now(UTC) + timedelta(days=5))
    session.add(g)
    await session.commit()
    session.expire_all()  # DB'dan qayta yuklash (SQLite'da naive bo'lishi mumkin)
    g2 = await session.get(Group, -9500)
    assert effective_tier(g2) == "core"  # TypeError bo'lmaydi


async def test_on_paid_renewal_extends_no_crash(session: AsyncSession):
    """HIGH regressiya: 2-to'lov (mavjud naive tier_until) crash bermay uzaytiradi."""
    from vectorguard.modules.monetize.presentation.handlers import on_paid

    g = Group(id=-9501, title="G", tier="core", tier_until=datetime.now(UTC) + timedelta(days=10))
    session.add(g)
    await session.commit()
    session.expire_all()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-9501, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en"),
        successful_payment=SimpleNamespace(invoice_payload="core:-9501", total_amount=250),
        answer=AsyncMock(),
    )
    await on_paid(msg, session)
    g2 = await session.get(Group, -9501)
    assert g2 is not None and g2.tier_until is not None
    left = g2.tier_until.replace(tzinfo=UTC) - datetime.now(UTC)
    assert left > timedelta(days=30)  # 10 kundan uzaytirildi


async def test_lock_batch_respects_limit(
    session: AsyncSession, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
):
    """HIGH regressiya: /lock batch tarif limitini chetlab o'tmaydi (loop ichida enforce)."""
    monkeypatch.setitem(tiers.TIER_LIMITS["free"], "locks", 2)
    from sqlalchemy import select

    from vectorguard.modules.locks.presentation.handlers import cmd_lock
    from vectorguard.shared.infrastructure.db.models import Lock as LockModel

    gid = -9510
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text="/lock url forward media sticker photo",
        answer=AsyncMock(),
        message_id=1,
    )
    await cmd_lock(msg, mock_bot, session)
    locks = (
        (await session.execute(select(LockModel.lock_type).where(LockModel.group_id == gid)))
        .scalars()
        .all()
    )
    assert len(locks) == 2  # free limit=2 → 5 so'ralsa ham faqat 2 ta


# ── /starbalance (ROOT, get_my_star_balance) ──────────────────────────────────


async def test_starbalance_root_gate(session, mock_bot):
    from types import SimpleNamespace

    from vectorguard.modules.monetize.presentation.handlers import cmd_starbalance

    mock_bot.get_my_star_balance = AsyncMock(
        return_value=SimpleNamespace(amount=42, nanostar_amount=None)
    )
    # non-ROOT → jim
    m1 = SimpleNamespace(from_user=SimpleNamespace(id=999, language_code="en"), answer=AsyncMock())
    await cmd_starbalance(m1, mock_bot, session)
    m1.answer.assert_not_awaited()
    # ROOT → balans
    m2 = SimpleNamespace(
        from_user=SimpleNamespace(id=1808327630, language_code="en"), answer=AsyncMock()
    )
    await cmd_starbalance(m2, mock_bot, session)
    m2.answer.assert_awaited_once()
    assert "42" in m2.answer.await_args.args[0]


# ── /clone real white-label (managed bot) ─────────────────────────────────────


async def test_managed_bot_created_provisions(session, mock_bot, monkeypatch):
    from types import SimpleNamespace

    from vectorguard.modules.monetize.presentation import handlers as monetize

    prov = AsyncMock(return_value=(SimpleNamespace(id=99), True))  # (bot, activated)
    monkeypatch.setattr(monetize, "provision_clone", prov)
    mock_bot.get_managed_bot_token = AsyncMock(return_value="99:AAtok")
    msg = SimpleNamespace(
        from_user=SimpleNamespace(id=1808327630, language_code="en"),  # ROOT
        managed_bot_created=SimpleNamespace(bot_user=SimpleNamespace(id=99, username="myclonebot")),
        answer=AsyncMock(),
    )
    await monetize.on_managed_bot_created(msg, mock_bot, session)
    prov.assert_awaited_once()
    args = prov.await_args.args
    assert args[1] == "99:AAtok" and args[2] == 1808327630 and args[3] == "myclonebot"
    assert "myclonebot" in msg.answer.await_args.args[0]


async def test_managed_bot_created_gated(session, mock_bot, monkeypatch):
    from types import SimpleNamespace

    from vectorguard.modules.monetize.presentation import handlers as monetize

    prov = AsyncMock()
    monkeypatch.setattr(monetize, "provision_clone", prov)
    mock_bot.get_managed_bot_token = AsyncMock(return_value="99:AAtok")
    msg = SimpleNamespace(  # non-ROOT, premium guruhsiz
        from_user=SimpleNamespace(id=999, language_code="en"),
        managed_bot_created=SimpleNamespace(bot_user=SimpleNamespace(id=99, username="x")),
        answer=AsyncMock(),
    )
    await monetize.on_managed_bot_created(msg, mock_bot, session)
    prov.assert_not_awaited()  # huquq yo'q → provisioning yo'q


async def test_provision_clone_persists_and_registers(session, monkeypatch):
    from types import SimpleNamespace

    from vectorguard.modules.clone.infrastructure import clone
    from vectorguard.shared.infrastructure.core import registry
    from vectorguard.shared.infrastructure.db.models import CloneBot

    monkeypatch.setattr(clone, "_activate", AsyncMock(return_value=True))
    monkeypatch.setattr(registry, "register_bot", lambda tok: SimpleNamespace(id=990099))
    bot, activated = await clone.provision_clone(
        session, "990099:AAtok", owner_user_id=555, username="c"
    )
    assert bot.id == 990099 and activated is True
    from vectorguard.shared.infrastructure.core.crypto import decrypt_secret, is_encrypted

    row = await session.get(CloneBot, 990099)
    assert row is not None and row.owner_user_id == 555
    assert is_encrypted(row.token)  # DB'da shifrlangan saqlanadi
    assert decrypt_secret(row.token) == "990099:AAtok"  # to'g'ri deshifrlanadi


async def test_managed_bot_created_pending_when_webhook_fails(session, mock_bot, monkeypatch):
    """Webhook o'rnatilmasa (activated=False) → clone_pending (clone_done EMAS)."""
    from types import SimpleNamespace

    from vectorguard.i18n import t
    from vectorguard.modules.monetize.presentation import handlers as monetize

    monkeypatch.setattr(
        monetize, "provision_clone", AsyncMock(return_value=(SimpleNamespace(id=99), False))
    )
    mock_bot.get_managed_bot_token = AsyncMock(return_value="99:AAtok")
    msg = SimpleNamespace(
        from_user=SimpleNamespace(id=1808327630, language_code="en"),
        managed_bot_created=SimpleNamespace(bot_user=SimpleNamespace(id=99, username="c")),
        answer=AsyncMock(),
    )
    await monetize.on_managed_bot_created(msg, mock_bot, session)
    assert msg.answer.await_args.args[0] == t("clone_pending", "en", username="c")


async def test_load_clones_skips_bad_token(session, monkeypatch):
    """Bitta buzuq token qolganlarini to'xtatmaydi (per-row izolyatsiya)."""
    from vectorguard.modules.clone.infrastructure import clone
    from vectorguard.shared.infrastructure.core import registry
    from vectorguard.shared.infrastructure.db.models import CloneBot

    session.add(CloneBot(bot_id=111, owner_user_id=1, token="brokentoken"))
    session.add(CloneBot(bot_id=222, owner_user_id=1, token="222:AAgood"))
    await session.commit()
    calls: list[str] = []

    def fake_register(tok: str):
        if ":" not in tok:
            raise ValueError("bad token")
        calls.append(tok)

    monkeypatch.setattr(registry, "register_bot", fake_register)
    n = await clone.load_clones(session)
    assert n == 1 and calls == ["222:AAgood"]  # buzuq o'tkazildi, yaxshisi yuklandi
