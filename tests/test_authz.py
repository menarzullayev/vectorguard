"""Authz regressiyalari — panel callback middleware + connections gate + clean-cmd targeting.

Review topilmalari (whkhe1erd) uchun qulf: non-admin panel callback'larni bosolmaydi,
/connection & /disconnect faqat DM'da + admin, clean_commands begona bot buyruqlarini
o'chirmaydi.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, User
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.connections.presentation import handlers as connections
from vectorguard.modules.panel.presentation import handlers as panel
from vectorguard.shared.infrastructure.db.models import Connection
from vectorguard.shared.presentation.cleancmd import _addressed_to_us


# ── _panel_group_id: turli callback formatlardan guruh id'ini ajratish ──────────
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ("p:stats:-100500", -100500),  # p:sub:GID → oxirgi bo'lak
        ("p:locks:-100500", -100500),
        ("ts:-100500:15", -100500),  # ts:GID:qiymat → o'rtadagi bo'lak
        ("ls:-100500:uz", -100500),
        ("lk:-100500:media", -100500),
        ("wc:-100500", -100500),  # wc:GID
        ("cs:-100500", -100500),
        ("g:-100500", -100500),  # g:GID
        ("g:home", None),  # uy tugmasi — guruhga bog'liq emas
        ("help:cat:bans", None),  # panel emas
        ("pv:full", None),  # "p:" bilan boshlanmaydi (startswith)
        ("p:stats: -1001", None),  # bo'shliqli id → parse bo'lmaydi (soxta)
        ("ts:-1_001:5", None),  # pastki chiziqli id → soxta
        ("ts:²:5", None),  # `²` .isdigit()=True lekin int() yiqiladi → None
    ],
)
def test_panel_group_id(data: str, expected: int | None) -> None:
    assert panel._panel_group_id(data) == expected


def _cq(data: str, uid: int, bot) -> CallbackQuery:
    cq = CallbackQuery.model_construct(
        id="1",
        from_user=User(id=uid, is_bot=False, first_name="X"),
        chat_instance="ci",
        data=data,
    )
    return cq.as_(bot)


async def test_panel_middleware_blocks_non_admin(mock_bot) -> None:
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="member"))
    handler = AsyncMock(return_value="HANDLED")
    mw = panel.PanelAuthMiddleware()
    out = await mw(handler, _cq("p:stats:-100500", 999, mock_bot), {"bot": mock_bot})
    assert out is None  # handler chaqirilmadi
    handler.assert_not_awaited()


async def test_panel_middleware_allows_admin(mock_bot) -> None:
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    handler = AsyncMock(return_value="HANDLED")
    mw = panel.PanelAuthMiddleware()
    out = await mw(handler, _cq("p:stats:-100500", 7, mock_bot), {"bot": mock_bot})
    assert out == "HANDLED"
    handler.assert_awaited_once()


async def test_panel_middleware_blocks_forged_unparseable(mock_bot) -> None:
    """Soxta/buzilgan gated callback (guruh id parse bo'lmaydi) → FAIL-CLOSED rad."""
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    handler = AsyncMock(return_value="HANDLED")
    mw = panel.PanelAuthMiddleware()
    out = await mw(handler, _cq("ts:-1_001:5", 7, mock_bot), {"bot": mock_bot})
    assert out is None  # handler chaqirilmadi
    handler.assert_not_awaited()
    mock_bot.get_chat_member.assert_not_awaited()  # admin tekshiruvigacha yetmadi


async def test_panel_middleware_allows_home(mock_bot) -> None:
    """g:home guruhsiz — authz shart emas, o'tadi."""
    handler = AsyncMock(return_value="HANDLED")
    mw = panel.PanelAuthMiddleware()
    out = await mw(handler, _cq("g:home", 999, mock_bot), {"bot": mock_bot})
    assert out == "HANDLED"


async def test_panel_middleware_ignores_non_panel(mock_bot) -> None:
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="member"))
    handler = AsyncMock(return_value="HANDLED")
    mw = panel.PanelAuthMiddleware()
    # help: callback panel prefiksi emas → admin tekshiruvisiz o'tadi
    out = await mw(handler, _cq("help:cat:bans", 999, mock_bot), {"bot": mock_bot})
    assert out == "HANDLED"
    mock_bot.get_chat_member.assert_not_awaited()


# ── /connection: DM-only + panel ochishdan oldin admin re-check ─────────────────
def _dm(text: str, uid: int = 555):
    return SimpleNamespace(
        chat=SimpleNamespace(id=uid, type="private"),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        answer=AsyncMock(),
    )


async def test_connection_rechecks_admin(session: AsyncSession, mock_bot, monkeypatch):
    session.add(Connection(user_id=555, chat_id=-100500, title="G"))
    await session.commit()
    monkeypatch.setattr(connections, "_is_group_admin", AsyncMock(return_value=False))
    msg = _dm("/connection")
    await connections.cmd_connection(msg, mock_bot, session)
    # admin emas → panel OCHILMAYDI (reply_markup yo'q)
    assert msg.answer.await_args.kwargs.get("reply_markup") is None


async def test_connection_dm_only(session: AsyncSession, mock_bot):
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-100, type="supergroup"),
        from_user=SimpleNamespace(id=555, language_code="en"),
        text="/connection",
        answer=AsyncMock(),
    )
    await connections.cmd_connection(msg, mock_bot, session)
    assert msg.answer.await_args.kwargs.get("reply_markup") is None


async def test_disconnect_dm_only(session: AsyncSession):
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-100, type="supergroup"),
        from_user=SimpleNamespace(id=555, language_code="en"),
        text="/disconnect",
        answer=AsyncMock(),
    )
    session.add(Connection(user_id=555, chat_id=-100500, title="G"))
    await session.commit()
    await connections.cmd_disconnect(msg, session)
    assert await session.get(Connection, 555) is not None  # guruhda uzilmaydi


# ── clean_commands: faqat o'zimizga qaratilgan buyruq o'chiriladi ───────────────
async def test_addressed_bare_command(mock_bot) -> None:
    assert await _addressed_to_us(mock_bot, "/ban 123") is True


async def test_addressed_our_username(mock_bot) -> None:
    mock_bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    assert await _addressed_to_us(mock_bot, "/ban@joinentrybot 123") is True
    assert await _addressed_to_us(mock_bot, "/ban@JoinEntryBot") is True  # case-insensit.


async def test_addressed_other_bot_skipped(mock_bot) -> None:
    mock_bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    assert await _addressed_to_us(mock_bot, "/ban@MissRose_bot 123") is False
