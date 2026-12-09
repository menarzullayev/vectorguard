"""Onboarding: /start tugmalari, /help, /forgetme (to'liq o'chirish, warn saqlanadi)."""

from unittest.mock import AsyncMock

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.admin_ux.presentation.handlers import _delete_user_data
from vectorguard.shared.infrastructure.db.models import (
    ApprovedUser,
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
    Group,
    JoinRequest,
    Warn,
)
from vectorguard.shared.presentation.keyboards import start_keyboard

# ── /start klaviatura (Rose'dan farqli — ko'p qator, custom, monetizatsiya) ──


def test_start_keyboard_has_monetization_and_news():
    kb = start_keyboard("joinentrybot", "uz")
    cbs = [b.callback_data for row in kb.inline_keyboard for b in row if b.callback_data]
    urls = [b.url for row in kb.inline_keyboard for b in row if b.url]
    assert "start:premium" in cbs and "start:clone" in cbs  # monetizatsiya
    assert "start:help" in cbs and "start:privacy" in cbs
    assert any("BugVectorNews" in u for u in urls)  # news kanal
    assert len(kb.inline_keyboard) >= 5  # ko'p qator (Rose = 1)


def test_start_keyboard_button_styles():
    """Hammasiga rang sxemasi: primary(ko'k)/success(yashil)/danger(qizil), til oddiy."""
    from aiogram.enums import ButtonStyle

    kb = start_keyboard("joinentrybot", "uz")
    styled: dict[str, object] = {}
    for row in kb.inline_keyboard:
        for b in row:
            if b.style is None:
                continue
            if b.callback_data:
                key = b.callback_data
            elif b.web_app:
                key = "dashboard"
            elif b.url:
                key = "add" if "startgroup" in b.url else "news"
            else:
                key = "?"
            styled[key] = b.style
    assert styled["add"] == ButtonStyle.PRIMARY  # 🔵 Himoyalash
    assert styled["dashboard"] == ButtonStyle.PRIMARY  # 🔵 Boshqaruv paneli
    assert styled["start:help"] == ButtonStyle.PRIMARY  # 🔵 Yordam
    assert styled["start:premium"] == ButtonStyle.SUCCESS  # 🟢 Premium
    assert styled["start:clone"] == ButtonStyle.SUCCESS  # 🟢 Klon
    assert styled["guide"] == ButtonStyle.SUCCESS  # 🟢 Qo'llanma
    assert styled["news"] == ButtonStyle.SUCCESS  # 🟢 Yangiliklar
    assert styled["start:privacy"] == ButtonStyle.DANGER  # 🔴 Maxfiylik
    # til qatori — oddiy (style yo'q)
    assert "ul:uz" not in styled and "ul:ru" not in styled


# ── /forgetme to'liq o'chirish ────────────────────────────────────────────────


async def test_forgetme_deletes_personal_keeps_warns(session: AsyncSession):
    uid = 555
    session.add(Group(id=-100, title="G"))  # FK parent of the rows below (PostgreSQL, MySQL)
    session.add(ApprovedUser(group_id=-100, user_id=uid))
    session.add(
        JoinRequest(group_id=-100, bot_id=1, user_id=uid, full_name="X", query_id="q1", nonce="n1")
    )
    session.add(Federation(id="f1", name="F", owner_user_id=uid))  # egasi uid
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    session.add(FedAdmin(fed_id="f1", user_id=999))
    session.add(FedBan(fed_id="f1", user_id=888, banned_by=uid))  # uid bergan fedban
    session.add(FedSub(fed_id="f1", target_fed_id="f2"))
    session.add(FedAdmin(fed_id="f2", user_id=uid))  # boshqa fedda admin
    session.add(Warn(group_id=-100, user_id=uid, admin_id=1, reason="spam"))  # QOLADI
    await session.commit()

    ap, fed, fb = await _delete_user_data(session, uid)
    assert (ap, fed, fb) == (1, 1, 1)

    async def cnt(model, cond) -> int:
        return await session.scalar(select(func.count()).select_from(model).where(cond)) or 0

    # shaxsiy ma'lumot butunlay o'chdi
    assert await cnt(ApprovedUser, ApprovedUser.user_id == uid) == 0
    assert await cnt(JoinRequest, JoinRequest.user_id == uid) == 0
    assert await cnt(Federation, Federation.id == "f1") == 0
    assert await cnt(FedChat, FedChat.fed_id == "f1") == 0
    assert await cnt(FedSub, FedSub.fed_id == "f1") == 0
    assert await cnt(FedAdmin, FedAdmin.user_id == uid) == 0  # ikkala fed roli ham
    assert await cnt(FedBan, FedBan.banned_by == uid) == 0  # o'zi bergan banlar
    # WARN QOLADI (moderatsiya yaxlitligi)
    assert await cnt(Warn, Warn.user_id == uid) == 1


async def test_forgetme_only_own_fed(session: AsyncSession):
    """Boshqa egadagi federatsiya TEGILMAYDI."""
    session.add(Federation(id="other", name="O", owner_user_id=777))  # boshqa ega
    session.add(FedChat(chat_id=-1, fed_id="other"))
    await session.commit()
    await _delete_user_data(session, 555)  # 555 boshqa fed egasi emas
    left = await session.scalar(
        select(func.count()).select_from(Federation).where(Federation.id == "other")
    )
    assert left == 1  # tegilmadi


async def test_help_command_sends_native_rich(session: AsyncSession, mock_bot: AsyncMock):
    from types import SimpleNamespace

    from vectorguard.modules.commands.presentation.handlers import cmd_help

    mock_bot.send_rich_message = AsyncMock()
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=5),
        from_user=SimpleNamespace(id=1, language_code="uz"),
        answer=AsyncMock(),
    )
    await cmd_help(msg, mock_bot, session)
    mock_bot.send_rich_message.assert_awaited_once()  # native rich (intro)
    kw = mock_bot.send_rich_message.await_args.kwargs
    assert "<h3>" in kw["rich_message"].html
    assert kw["reply_markup"] is not None  # kategoriya tugmalari


def test_help_content_current_and_rich():
    """Help: ~30 mayda kategoriya (Rose kabi) + yangi user-buyruqlar bor."""
    import re

    from vectorguard.shared.presentation import help_content as hc

    all_cmds = " ".join(cmds for *_, cmds in hc.HELP_CATEGORIES)
    cmd_set = set(re.findall(r"/([a-z]+)", all_cmds))
    for c in ("policy", "getdata", "delreaction", "purgereactions", "unwarn", "demote", "clone"):
        assert c in cmd_set, f"/{c} help'da yetishmaydi"
    assert len(hc.HELP_CATEGORIES) >= 25  # Rose kabi mayda (10 emas)
    for lang in ("uz", "ru", "en"):
        h = hc.help_html(lang)
        assert "<h3>" in h and "<tg-emoji" in h  # rich intro


def test_help_drilldown_content():
    """Drill-down: 3/qator tugmalar + har kategoriya batafsil (sintaksis+tavsif)."""
    from vectorguard.shared.presentation import help_content as hc

    hc.reload_details()
    cbs = [b.callback_data for row in hc.help_menu_kb("uz").inline_keyboard for b in row]
    assert cbs == [f"help:cat:{k}" for k, *_ in hc.HELP_CATEGORIES]
    assert all(len(row) <= 3 for row in hc.help_menu_kb("uz").inline_keyboard)
    # har kategoriya batafsil rich: sarlavha + Telegram-safe escaping
    for key, *_ in hc.HELP_CATEGORIES:
        for lang in ("uz", "ru", "en"):
            d = hc.category_detail_html(lang, key)
            assert "<h3>" in d
            assert "&amp;lt" not in d and "&#x27;" not in d
    # bans batafsil — buyruq sintaksisi + tavsif (flat manbadan)
    bd = hc.category_detail_html("uz", "bans")
    assert "/ban" in bd and "&lt;reply" in bd and "<code>" in bd
    # doc-kategoriya (formatting) — fillings ko'rsatiladi
    assert "{first}" in hc.category_detail_html("uz", "formatting")
    # fallback plain — Telegram-HTML xavfsiz (h3/ul yo'q)
    p = hc.category_detail_plain("en", "locks")
    assert "<b>" in p and "<h3>" not in p and "<ul>" not in p
