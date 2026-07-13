"""Business Bot `.ad` on-behalf handler (Telegram Business Connection)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.handlers import business
from vectorguard.db.models import BizConnection

ROOT = 1808327630  # settings.root_admins ichida
BCID = "biz_conn_123"


def _bc(user_id: int = ROOT, can_delete: bool = True, enabled: bool = True):
    return SimpleNamespace(
        id=BCID,
        user=SimpleNamespace(id=user_id),
        is_enabled=enabled,
        rights=SimpleNamespace(can_delete_all_messages=can_delete),
    )


def _bmsg(text: str, uid: int = ROOT, chat_id: int = 555):
    return SimpleNamespace(
        text=text, message_id=99, business_connection_id=BCID,
        from_user=SimpleNamespace(id=uid),
        chat=SimpleNamespace(id=chat_id, type="private"),
    )


# ── business_connection saqlash ─────────────────────────────────────────────────
async def test_connection_stored(session: AsyncSession):
    await business.on_business_connection(business_connection=_bc(), session=session)
    row = await session.get(BizConnection, BCID)
    assert row is not None
    assert row.user_id == ROOT and row.can_delete is True and row.is_enabled is True


async def test_connection_updated(session: AsyncSession):
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=False, is_enabled=True))
    await session.commit()
    await business.on_business_connection(
        business_connection=_bc(can_delete=True, enabled=False), session=session
    )
    row = await session.get(BizConnection, BCID)
    assert row.can_delete is True and row.is_enabled is False


# ── `.ad` trigger ────────────────────────────────────────────────────────────────
async def test_ad_sends_and_deletes(session: AsyncSession, mock_bot):
    mock_bot.delete_business_messages = AsyncMock()
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=True, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg(".ad"), mock_bot, session)
    mock_bot.delete_business_messages.assert_awaited_once()   # trigger o'chirildi
    mock_bot.send_photo.assert_awaited_once()                 # reklama yuborildi
    # ega nomidan (business_connection_id) yuborildi
    assert mock_bot.send_photo.await_args.kwargs["business_connection_id"] == BCID


async def test_ad_alias_reklama(session: AsyncSession, mock_bot):
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=True, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg(".reklama"), mock_bot, session)
    mock_bot.send_photo.assert_awaited_once()


async def test_ad_non_owner_ignored(session: AsyncSession, mock_bot):
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=True, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg(".ad", uid=99999), mock_bot, session)
    mock_bot.send_photo.assert_not_awaited()   # ega emas → e'tiborsiz


async def test_ad_non_root_owner_ignored(session: AsyncSession, mock_bot):
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=42, can_delete=True, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg(".ad", uid=42), mock_bot, session)
    mock_bot.send_photo.assert_not_awaited()   # ega ROOT emas → suiiste'mol oldini


async def test_non_trigger_ignored(session: AsyncSession, mock_bot):
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=True, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg("salom qalaysiz"), mock_bot, session)
    mock_bot.send_photo.assert_not_awaited()


async def test_ad_no_delete_right_still_sends(session: AsyncSession, mock_bot):
    mock_bot.delete_business_messages = AsyncMock()
    mock_bot.send_photo = AsyncMock()
    session.add(BizConnection(id=BCID, user_id=ROOT, can_delete=False, is_enabled=True))
    await session.commit()
    await business.on_business_message(_bmsg(".ad"), mock_bot, session)
    mock_bot.delete_business_messages.assert_not_awaited()   # huquq yo'q → o'chirmaydi
    mock_bot.send_photo.assert_awaited_once()                # reklama baribir yuboriladi


async def test_ad_unknown_connection_ignored(session: AsyncSession, mock_bot):
    mock_bot.send_photo = AsyncMock()
    # BizConnection saqlanmagan
    await business.on_business_message(_bmsg(".ad"), mock_bot, session)
    mock_bot.send_photo.assert_not_awaited()
