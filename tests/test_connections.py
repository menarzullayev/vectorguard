"""Connections (Faza 4): /connect DM'dan guruh panelini ochadi + ulanishni saqlaydi."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.connections.presentation import handlers as connections
from vectorguard.shared.infrastructure.db.models import Connection, Group


def _dm(text: str, uid: int = 555):
    return SimpleNamespace(
        chat=SimpleNamespace(id=uid, type="private"),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        answer=AsyncMock(),
    )


async def test_connect_stores_and_opens_panel(session: AsyncSession, mock_bot, monkeypatch):
    monkeypatch.setattr(connections, "_is_group_admin", AsyncMock(return_value=True))
    session.add(Group(id=-100500, title="MyGroup"))
    await session.commit()
    msg = _dm("/connect -100500")
    await connections.cmd_connect(msg, mock_bot, session)
    conn = await session.get(Connection, 555)
    assert conn is not None and conn.chat_id == -100500  # ulanish saqlandi
    msg.answer.assert_awaited()
    assert msg.answer.await_args.kwargs.get("reply_markup") is not None  # panel ochildi


async def test_connect_non_admin_blocked(session: AsyncSession, mock_bot, monkeypatch):
    monkeypatch.setattr(connections, "_is_group_admin", AsyncMock(return_value=False))
    await connections.cmd_connect(_dm("/connect -100500"), mock_bot, session)
    assert await session.get(Connection, 555) is None  # admin emas → ulanmadi


async def test_connect_dm_only(session: AsyncSession, mock_bot):
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=-100, type="supergroup"),
        from_user=SimpleNamespace(id=555, language_code="en"),
        text="/connect -100500",
        answer=AsyncMock(),
    )
    await connections.cmd_connect(msg, mock_bot, session)
    assert await session.get(Connection, 555) is None  # guruhda ishlamaydi


async def test_disconnect(session: AsyncSession, mock_bot):
    session.add(Connection(user_id=555, chat_id=-100500, title="G"))
    await session.commit()
    await connections.cmd_disconnect(_dm("/disconnect"), session)
    assert await session.get(Connection, 555) is None
