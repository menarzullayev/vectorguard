"""O'sish: startgroup ref, manba yozish, kogorta (ushlab qolish), referal mukofoti va kreditlar."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from aiogram.filters import CommandObject
from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.application import growth as growth_app
from vectorguard.shared.domain import growth as growth_rules
from vectorguard.shared.domain.tiers import effective_tier
from vectorguard.shared.domain.time import as_utc
from vectorguard.shared.infrastructure import growth as growth_db
from vectorguard.shared.infrastructure.db.models import Group, User, UserActivity

NOW = datetime.now(UTC)


async def _group(session: AsyncSession, gid: int, days_ago: float = 0, **kw: object) -> Group:
    g = Group(id=gid, title=f"g{gid}", created_at=NOW - timedelta(days=days_ago), **kw)
    session.add(g)
    await session.commit()
    return g


async def _active(session: AsyncSession, gid: int, days_ago: int = 1) -> None:
    session.add(
        UserActivity(
            day=(NOW - timedelta(days=days_ago)).date(), user_id=1, kind="join", group_id=gid
        )
    )
    await session.commit()


def test_parse_ref():
    assert growth_rules.parse_ref("r12345") == ("r12345", 12345)
    assert growth_rules.parse_ref("tg_dev") == ("tg_dev", None)
    assert growth_rules.parse_ref("true") == (None, None)  # oddiy startgroup
    assert growth_rules.parse_ref("bad ref!") == (None, None)
    assert growth_rules.parse_ref(None) == (None, None)


def test_add_to_group_url_carries_ref_and_admin_rights():
    url = growth_rules.add_to_group_url("joinentrybot", "r7")
    assert url.startswith("https://t.me/joinentrybot?startgroup=r7&admin=")
    assert "restrict_members" in url and "invite_users" in url and "delete_messages" in url


async def test_record_source_only_new_group_and_no_self_referral(session: AsyncSession):
    g = await _group(session, -1)
    assert await growth_db.record_source(session, g, "r99", adder_id=99) is True
    assert g.source_ref == "r99" and g.referred_by is None  # o'zini o'zi tavsiya — yo'q
    assert (
        await growth_db.record_source(session, g, "tg_x", adder_id=5) is False
    )  # birinchisi qoladi

    fresh = await _group(session, -2)
    await growth_db.record_source(session, fresh, "r42", adder_id=7)
    assert fresh.referred_by == 42

    old = await _group(session, -3, days_ago=3)  # eski guruh qayta qo'shildi
    assert await growth_db.record_source(session, old, "r42", adder_id=7) is False
    assert old.referred_by is None


async def test_cohort_report_retention(session: AsyncSession):
    await _group(session, -10, days_ago=20, source_ref="tg_a", bot_present=True)  # ushlangan
    await _active(session, -10)
    await _group(session, -11, days_ago=20, source_ref="tg_a", bot_present=True)  # faolsiz
    await _group(session, -12, days_ago=20, source_ref="tg_a", bot_present=False)  # chiqib ketgan
    await _group(session, -13, days_ago=3, source_ref="tg_a", bot_present=True)  # hali 14 kun emas
    await _active(session, -13)
    await _group(session, -14, days_ago=30, owner_user_id=777, bot_present=True)  # o'zimizniki

    rep = await growth_db.cohort_report(session, exclude_owners={777})

    (a,) = rep
    assert (a.ref, a.added, a.present, a.eligible, a.retained) == ("tg_a", 4, 3, 3, 1)


async def test_due_referrals_requires_all_conditions(session: AsyncSession):
    ok = await _group(session, -20, days_ago=15, referred_by=5, member_count=25, bot_present=True)
    await _active(session, -20)
    small = await _group(
        session, -21, days_ago=15, referred_by=5, member_count=10, bot_present=True
    )
    await _active(session, -21)
    young = await _group(session, -22, days_ago=5, referred_by=5, member_count=50, bot_present=True)
    await _active(session, -22)
    await _group(
        session, -23, days_ago=15, referred_by=5, member_count=50, bot_present=True
    )  # faolsiz
    await _group(
        session,
        -24,
        days_ago=15,
        referred_by=5,
        member_count=50,
        bot_present=True,
        referral_rewarded=True,
    )
    await _active(session, -24)

    due = await growth_db.due_referrals(session)

    assert [g.id for g in due] == [ok.id]
    assert small not in due and young not in due


async def test_grant_reward_extends_premium_on_referrer_groups(session: AsyncSession):
    mine = await _group(
        session,
        -30,
        owner_user_id=5,
        bot_present=True,
        tier="premium",
        tier_until=NOW + timedelta(days=10),
    )
    gone = await _group(session, -31, owner_user_id=5, bot_present=False)

    assert await growth_db.grant_referral_reward(session, 5, 30) == 1

    left = as_utc(mine.tier_until) - NOW
    assert timedelta(days=39) < left <= timedelta(days=40)
    assert effective_tier(gone) == "free"


async def test_reward_saved_as_credit_then_applied_to_new_group(session: AsyncSession):
    assert await growth_db.grant_referral_reward(session, 8, 30) == 0
    assert (await session.get(User, 8)).premium_credit_days == 30

    g = await _group(session, -40, owner_user_id=8, bot_present=True)
    assert await growth_db.apply_premium_credit(session, 8, g) == 30
    assert effective_tier(g) == "premium"
    assert (await session.get(User, 8)).premium_credit_days == 0


async def test_start_payload_in_group_records_source(session: AsyncSession):
    from vectorguard.modules.commands.presentation.handlers import cmd_start

    g = await _group(session, -50)
    msg = Message.model_construct(
        message_id=1,
        date=NOW,
        chat=Chat(id=-50, type="supergroup"),
        from_user=TgUser(id=3, is_bot=False, first_name="A"),
        text="/start r12",
    )
    object.__setattr__(msg, "answer", AsyncMock())

    await cmd_start(msg, AsyncMock(), session, CommandObject(command="start", args="r12"))

    assert (g.source_ref, g.referred_by) == ("r12", 12)
    msg.answer.assert_not_awaited()  # guruhga shovqin yo'q


def test_branding_only_premium_can_hide():
    g = Group(id=-60, title="g", show_branding=False, tier="free")
    assert growth_rules.branding_enabled(g) is True  # free — o'chirolmaydi
    g.tier, g.tier_until = "premium", NOW + timedelta(days=5)
    assert growth_rules.branding_enabled(g) is False
    g.tier_until = NOW - timedelta(days=1)  # muddati tugadi — qaytadi
    assert growth_rules.branding_enabled(g) is True
    assert growth_rules.branding_enabled(None) is True


def test_branding_html_has_ref_link():
    html_ = growth_app.branding_html("uz", "joinentrybot", "welcome")
    assert "@joinentrybot" in html_ and "startgroup=welcome" in html_


async def test_antiad_enforced_text_carries_branding():
    from types import SimpleNamespace

    from vectorguard.modules.antiad.presentation.handlers import _enforced_text

    bot = AsyncMock()
    bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    on = await _enforced_text(bot, "uz", 1, "U", branding=True)
    off = await _enforced_text(bot, "uz", 1, "U", branding=False)
    assert "startgroup=antiad" in on and "startgroup" not in off


def test_webapp_url_carries_add_link():
    from aiogram.types import ChatJoinRequest

    from vectorguard.modules.join_request.presentation.handlers import _webapp_url

    ev = ChatJoinRequest.model_construct(chat=Chat(id=-1, type="supergroup", title="G"))
    url = _webapp_url(ev, 1, "n", "math", 5, "2+3", growth_rules.add_to_group_url("vg", "verify"))
    assert "add=https%3A%2F%2Ft.me%2Fvg%3Fstartgroup%3Dverify" in url


async def test_branding_command_premium_gate(session: AsyncSession, monkeypatch):
    from vectorguard.modules.commands.presentation import handlers as commands

    g = await _group(session, -70)
    monkeypatch.setattr(commands, "_is_admin", AsyncMock(return_value=True))
    replies: list[str] = []
    monkeypatch.setattr(
        commands, "reply_private", AsyncMock(side_effect=lambda m, t: replies.append(t))
    )
    msg = Message.model_construct(
        message_id=1,
        date=NOW,
        chat=Chat(id=-70, type="supergroup"),
        from_user=TgUser(id=3, is_bot=False, first_name="A"),
    )

    await commands.cmd_branding(msg, session, CommandObject(command="branding", args="off"))
    assert g.show_branding is True and "/upgrade" in replies[-1]

    g.tier, g.tier_until = "premium", NOW + timedelta(days=30)
    await commands.cmd_branding(msg, session, CommandObject(command="branding", args="off"))
    assert g.show_branding is False and "OFF" in replies[-1]
