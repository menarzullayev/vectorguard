"""Privacy: siyosat kontenti (chunking, bo'limlar), menyu, /getdata GDPR eksporti."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import CallbackQuery, Chat
from aiogram.types import Message as TgMessage
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

import vectorguard.modules.admin_ux.presentation.handlers as ax
from vectorguard.modules.admin_ux.presentation.handlers import _privacy_menu_kb
from vectorguard.shared.infrastructure.data_export import build_export
from vectorguard.shared.infrastructure.db.models import (
    ApprovedUser,
    FedAdmin,
    FedBan,
    Federation,
    Group,
    JoinRequest,
    ModLog,
    User,
    Warn,
)
from vectorguard.shared.presentation import privacy_content as pc

# ── Siyosat kontenti ──────────────────────────────────────────────────────────


def test_full_document_chunks_under_limit():
    """To'liq hujjat bo'laklarga bo'linadi, har biri Telegram chegarasida."""
    for lang in ("uz", "ru", "en"):
        chunks = pc.full_document(lang)
        assert chunks, f"{lang}: bo'sh"
        for c in chunks:
            assert len(c) <= 3800, f"{lang}: bo'lak {len(c)} > 3800"
    # uz eng uzun (~6.2k belgi) — bitta xabarga sig'maydi, ko'p bo'lak bo'ladi
    assert len(pc.full_document("uz")) >= 2
    assert "VectorGuard" in pc.full_document("uz")[0]


def test_full_document_covers_all_sections():
    joined = "\n".join(pc.full_document("en"))
    # 9 bo'limning har biridan belgi so'z bor
    assert "/getdata" in joined and "/forgetme" in joined
    assert "@BugVectorNews" in joined
    assert "<b>" in joined  # custom sarlavhalar/HTML


def test_section_message_has_heading_and_body():
    msg = pc.section_message("en", "collect")
    assert "What we collect" in msg  # sarlavha
    assert "Telegram user ID" in msg  # tana


def test_section_html_is_rich():
    """Bo'lim rich HTML: <h4> ikon+sarlavha + <ul> ro'yxat + custom emoji."""
    pc.reload_content()
    for key in ("collect", "rights"):
        h = pc.section_html("uz", key)
        assert "<h4>" in h and "<ul>" in h and "<li>" in h and "<tg-emoji" in h


async def test_send_section_native_rich():
    """pv:collect/rights → native rich xabar (send_rich_message), oddiy answer EMAS."""
    bot = SimpleNamespace(send_rich_message=AsyncMock())
    target = SimpleNamespace(chat=SimpleNamespace(id=555), answer=AsyncMock())
    await ax._send_section(target, bot, "uz", "collect")
    bot.send_rich_message.assert_awaited_once()
    target.answer.assert_not_awaited()


async def test_send_section_fallback_plain():
    """Rich fail → oddiy xabar fallback."""
    bot = SimpleNamespace(send_rich_message=AsyncMock(side_effect=_api_err()))
    target = SimpleNamespace(chat=SimpleNamespace(id=555), answer=AsyncMock())
    await ax._send_section(target, bot, "uz", "collect")
    target.answer.assert_awaited_once()


def test_ui_lookup_and_fallback():
    assert pc.ui("uz", "btn_policy") == "Maxfiylik siyosati"
    assert pc.ui("ru", "btn_getdata") == "Выгрузить данные"
    # noma'lum til → en fallback
    assert pc.ui("fr", "btn_policy") == "Privacy Policy"


def test_privacy_menu_keyboard_buttons():
    kb = _privacy_menu_kb("uz")
    cbs = [b.callback_data for row in kb.inline_keyboard for b in row if b.callback_data]
    for expected in ("pv:full", "pv:collect", "pv:rights", "pv:getdata", "pv:delete"):
        assert expected in cbs


def test_forgetme_confirm_custom_emoji():
    """O'chirish tasdiq tugmalari (Ha/Yo'q) ham custom-emoji ikonli."""
    from vectorguard.modules.admin_ux.presentation.handlers import _confirm_kb

    kb = _confirm_kb("uz")
    icons = [b.icon_custom_emoji_id for row in kb.inline_keyboard for b in row]
    assert len(icons) == 2 and all(icons)  # ikkalasida ham custom emoji


def test_privacy_menu_button_styles():
    """To'liq rangli: Siyosat/WebApp=primary, collect/rights/eksport=success, o'chirish=danger."""
    from aiogram.enums import ButtonStyle

    kb = _privacy_menu_kb("uz")
    styled: dict[str, object] = {}
    for row in kb.inline_keyboard:
        for b in row:
            if b.style is None:
                continue
            styled[b.callback_data or "webapp"] = b.style
    assert styled["pv:full"] == ButtonStyle.PRIMARY
    assert styled["pv:collect"] == ButtonStyle.SUCCESS
    assert styled["pv:rights"] == ButtonStyle.SUCCESS
    assert styled["pv:getdata"] == ButtonStyle.SUCCESS
    assert styled["pv:delete"] == ButtonStyle.DANGER  # 🔴 buzg'unchi
    assert styled.get("webapp") == ButtonStyle.PRIMARY  # WebApp (webhook_base_url bor)


# ── /getdata GDPR eksporti (Rose'dan kuchliroq) ───────────────────────────────


async def test_build_export_full(session: AsyncSession):
    uid = 555
    session.add(User(id=uid, language="uz"))
    session.add(Group(id=-100, title="UZ Dev", owner_user_id=uid))
    session.add(
        JoinRequest(
            group_id=-100,
            bot_id=1,
            user_id=uid,
            username="tester",
            full_name="Test User",
            query_id="q1",
            nonce="n1",
            status="approved",
            slide_ms=1840,
        )
    )
    session.add(Warn(group_id=-100, user_id=uid, admin_id=42, reason="spam", active=True))
    session.add(Warn(group_id=-100, user_id=222, admin_id=uid, reason="flood", active=True))
    session.add(ApprovedUser(group_id=-100, user_id=uid))
    session.add(Federation(id="f1", name="DevFed", owner_user_id=uid))
    session.add(FedAdmin(fed_id="f1", user_id=uid))
    session.add(FedBan(fed_id="f1", user_id=uid, banned_by=999, reason="raid"))  # olingan
    session.add(FedBan(fed_id="f1", user_id=888, banned_by=uid, reason="bot"))  # berilgan
    session.add(ModLog(group_id=-100, actor_id=uid, target_id=222, action="ban"))  # actor
    session.add(ModLog(group_id=-100, actor_id=1, target_id=uid, action="warn"))  # target
    await session.commit()

    data, summary, summary_html = await build_export(session, uid, name="Test User", lang="uz")

    # metadata bloki (Rose'da yo'q)
    assert data["_export"]["schema_version"] == "1.0"
    assert data["_export"]["subject_user_id"] == uid
    assert data["_export"]["generated_at"].endswith("Z")
    assert "/forgetme" in data["_export"]["note"]

    assert data["identity"]["user_id"] == uid
    assert data["identity"]["language"] == "uz"

    # guruh NOMI yechilgan (Rose faqat raqamli id beradi)
    jr = data["join_requests"]
    assert len(jr) == 1 and jr[0]["group_title"] == "UZ Dev"
    assert jr[0]["slide_ms"] == 1840 and jr[0]["status"] == "approved"

    assert len(data["warnings_received"]) == 1
    assert data["warnings_received"][0]["group_title"] == "UZ Dev"
    assert data["warnings_received"][0]["admin_id"] == 42
    assert len(data["warnings_issued"]) == 1
    assert data["warnings_issued"][0]["target_user_id"] == 222

    assert len(data["approvals"]) == 1
    assert len(data["federations_owned"]) == 1
    assert data["federations_owned"][0]["name"] == "DevFed"
    assert len(data["fed_admin_roles"]) == 1
    assert data["fed_admin_roles"][0]["fed_name"] == "DevFed"
    assert len(data["fed_bans_received"]) == 1
    assert len(data["fed_bans_issued"]) == 1

    roles = sorted(m["role"] for m in data["mod_logs"])
    assert roles == ["actor", "target"]

    assert len(data["groups_with_bot"]) == 1
    assert data["groups_with_bot"][0]["group_title"] == "UZ Dev"
    assert "settings" in data["groups_with_bot"][0]

    # inson-o'qishbop xulosa (Rose faqat JSON beradi)
    assert "Test User" in summary and str(uid) in summary
    assert "/forgetme" in summary
    # native rich xulosa HTML — sarlavha + ro'yxat + custom emoji
    assert "<h4>" in summary_html and "<ul>" in summary_html and "<tg-emoji" in summary_html


async def test_build_export_empty_user(session: AsyncSession):
    """Ma'lumoti yo'q foydalanuvchi — bo'sh, lekin buzilmaydigan tuzilma."""
    data, summary, _html = await build_export(session, 999, name="Nobody", lang="en")
    assert data["identity"]["user_id"] == 999
    assert data["join_requests"] == []
    assert data["warnings_received"] == []
    assert data["groups_with_bot"] == []
    assert isinstance(summary, str) and "Nobody" in summary


def test_policy_sections_use_real_newlines():
    """Bulletli bo'limlar haqiqiy newline bilan (literal \\n EMAS)."""
    pc.reload_content()
    for key in ("collect", "doWith", "doNot", "rights"):
        s = pc.section("en", key)
        assert "\n" in s, f"{key}: newline yo'q"
        assert "\\n" not in s, f"{key}: literal backslash-n qolgan"


# ── DM-only leak guard (callback path — review HIGH topilma regressiyasi) ─────


def _cb(chat_type: str, data: str, uid: int = 555) -> CallbackQuery:
    chat = Chat.model_construct(id=(-100 if chat_type != "private" else uid), type=chat_type)
    message = TgMessage.model_construct(message_id=1, chat=chat)
    user = TgUser.model_construct(id=uid, is_bot=False, first_name="T", language_code="uz")
    return CallbackQuery.model_construct(
        id="1", from_user=user, chat_instance="ci", message=message, data=data
    )


async def test_pv_getdata_blocked_in_group(session: AsyncSession, monkeypatch):
    """Guruhda pv:getdata bosilsa — eksport YUBORILMAYDI (leak oldini), alert chiqadi."""
    sent = AsyncMock()
    monkeypatch.setattr(ax, "_send_getdata", sent)
    answered = AsyncMock()
    monkeypatch.setattr(CallbackQuery, "answer", answered)
    await ax.cb_pv_getdata(_cb("supergroup", "pv:getdata"), AsyncMock(), session)
    sent.assert_not_awaited()  # ma'lumot guruhga to'kilmadi
    answered.assert_awaited()  # DM-only alert
    assert answered.await_args.kwargs.get("show_alert") is True


async def test_pv_getdata_runs_in_private(session: AsyncSession, monkeypatch):
    """DM'da pv:getdata — eksport ishga tushadi."""
    sent = AsyncMock()
    monkeypatch.setattr(ax, "_send_getdata", sent)
    monkeypatch.setattr(CallbackQuery, "answer", AsyncMock())
    await ax.cb_pv_getdata(_cb("private", "pv:getdata"), AsyncMock(), session)
    sent.assert_awaited_once()


async def test_start_privacy_menu_not_posted_in_group(session: AsyncSession, monkeypatch):
    """Guruhda 'start:privacy' bosilsa — export/delete tugmali menyu OCHILMAYDI."""
    answered = AsyncMock()
    monkeypatch.setattr(CallbackQuery, "answer", answered)
    posted = AsyncMock()
    monkeypatch.setattr(TgMessage, "answer", posted)
    await ax.cb_start_privacy(_cb("supergroup", "start:privacy"), session)
    posted.assert_not_called()  # menyu guruhga chiqmadi
    assert answered.await_args.kwargs.get("show_alert") is True


# ── Telegraph Instant View — /policy BITTA rich post (2 emas) ──────────────────


def test_telegraph_build_content_structure():
    from vectorguard.shared.presentation import telegraph

    for lang in ("uz", "ru", "en"):
        c = telegraph.build_content(lang)
        assert isinstance(c, list) and len(c) > 5
        for node in c:
            assert isinstance(node, (str, dict))
            if isinstance(node, dict):
                assert "tag" in node  # har element valid Node
        tags = [n["tag"] for n in c if isinstance(n, dict)]
        assert "h4" in tags and "p" in tags and "ul" in tags


def test_telegraph_url_shipped():
    pc.reload_content()
    url = pc.telegraph_url("uz")
    assert url and "telegra.ph" in url  # data/policy_telegraph.json ship qilingan


def test_full_html_one_rich_message():
    """Native rich xabar — akkordeon: <details>/<summary> yig'iladigan bo'limlar."""
    pc.reload_content()
    for lang in ("uz", "ru", "en"):
        h = pc.full_html(lang)
        assert "<h3>" in h and "<details>" in h and "<summary>" in h
        assert "<ul>" in h and "<li>" in h
        # har bo'lim bitta <details> (8 ta: 7 SECTION_ORDER + footer)
        assert h.count("<details>") == len(pc.SECTION_ORDER) + 1
        # custom emoji: sarlavha shield + har bo'lim summary ikoni (1 + 8 = 9)
        assert h.count("<tg-emoji") == len(pc.SECTION_ORDER) + 2
        assert len(h) > 4096  # oddiy xabar limitidan katta


def _api_err():
    from aiogram.exceptions import TelegramAPIError

    return TelegramAPIError(method=None, message="fail")


async def test_send_policy_native_rich():
    """1-bosqich: native sendRichMessage ishlasa — BITTA rich xabar, boshqa post yo'q."""
    bot = SimpleNamespace(send_rich_message=AsyncMock())
    target = SimpleNamespace(chat=SimpleNamespace(id=555), answer=AsyncMock())
    await ax._send_policy(target, bot, "uz")
    bot.send_rich_message.assert_awaited_once()
    target.answer.assert_not_awaited()  # rich ishladi
    assert bot.send_rich_message.await_args.kwargs.get("rich_message") is not None


async def test_send_policy_fallback_telegraph(monkeypatch):
    """2-bosqich: rich fail + Telegraph URL bor → Instant View link-post."""
    bot = SimpleNamespace(send_rich_message=AsyncMock(side_effect=_api_err()))
    monkeypatch.setattr(pc, "telegraph_url", lambda _l: "https://telegra.ph/Test-Page")
    target = SimpleNamespace(chat=SimpleNamespace(id=555), answer=AsyncMock())
    await ax._send_policy(target, bot, "uz")
    target.answer.assert_awaited_once()
    assert target.answer.await_args.kwargs.get("link_preview_options") is not None
    assert "telegra.ph/Test-Page" in target.answer.await_args.args[0]


async def test_send_policy_fallback_chunks(monkeypatch):
    """3-bosqich: rich fail + Telegraph yo'q → chunked matn."""
    bot = SimpleNamespace(send_rich_message=AsyncMock(side_effect=_api_err()))
    monkeypatch.setattr(pc, "telegraph_url", lambda _l: None)
    target = SimpleNamespace(chat=SimpleNamespace(id=555), answer=AsyncMock())
    await ax._send_policy(target, bot, "uz")
    assert target.answer.await_count >= 2  # bo'laklarga bo'lindi
