"""P4 — per-tur clean (service/command) mask + enforcement + buyruqlar."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.moderation.presentation.handlers import (
    clean_service_messages,
    cmd_cleanservice,
)
from vectorguard.shared.domain.clean import (
    COMMAND_BITS,
    SERVICE_BITS,
    mask_from_names,
    service_bit,
    should_clean,
)
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group


def test_domain_clean():
    assert service_bit("new_chat_members") == SERVICE_BITS["join"]
    assert service_bit("pinned_message") == SERVICE_BITS["pin"]
    assert service_bit("unknown_type") == 0
    assert (
        mask_from_names(["join", "pin"], SERVICE_BITS) == SERVICE_BITS["join"] | SERVICE_BITS["pin"]
    )
    assert mask_from_names(["all"], SERVICE_BITS) == 0  # all → hammasi
    assert mask_from_names(["bogus"], SERVICE_BITS) == 0  # noma'lum e'tiborsiz
    assert should_clean(0, 5) is True  # mask 0 → hammasi
    assert should_clean(SERVICE_BITS["join"], SERVICE_BITS["join"]) is True
    assert should_clean(SERVICE_BITS["join"], SERVICE_BITS["pin"]) is False
    assert should_clean(5, 0) is False  # noma'lum tur hech qachon


def _svc_msg(gid: int, **content: object) -> Message:
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC), chat=Chat(id=gid, type="supergroup"), **content
    )


async def test_clean_service_mask_selective(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9500
    session.add(
        Group(id=gid, title="T", clean_service=True, clean_service_mask=SERVICE_BITS["join"])
    )
    await session.commit()
    # join xabari → mask'da bor → o'chadi
    await clean_service_messages(
        _svc_msg(gid, new_chat_members=[TgUser(id=2, is_bot=False, first_name="N")]),
        mock_bot,
        session,
    )
    mock_bot.delete_message.assert_awaited_once()
    mock_bot.delete_message.reset_mock()
    # pin xabari → mask'da yo'q → o'chmaydi
    await clean_service_messages(_svc_msg(gid, pinned_message=object()), mock_bot, session)
    mock_bot.delete_message.assert_not_called()


def _cmd_msg(gid: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="T"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text=text,
        answer=AsyncMock(),
        message_id=1,
    )


async def test_cmd_cleanservice_sets_mask(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9501
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache.pop(gid, None)
    await cmd_cleanservice(_cmd_msg(gid, "/cleanservice join leave"), mock_bot, session)
    g = await session.get(Group, gid)
    assert g is not None and g.clean_service is True
    assert g.clean_service_mask == SERVICE_BITS["join"] | SERVICE_BITS["leave"]
    await cmd_cleanservice(_cmd_msg(gid, "/cleanservice off"), mock_bot, session)
    await session.refresh(g)
    assert g.clean_service is False


async def test_clean_mask_export_import(session: AsyncSession):
    from vectorguard.modules.admin_ux.presentation.handlers import _apply_import, _build_export

    src = Group(
        id=-9600,
        title="S",
        clean_service=True,
        clean_service_mask=SERVICE_BITS["photo"] | SERVICE_BITS["title"],
        clean_commands=True,
        clean_command_mask=COMMAND_BITS["admin"],
    )
    session.add(src)
    await session.commit()
    data = await _build_export(session, src)
    assert data["group"]["clean_service_mask"] == SERVICE_BITS["photo"] | SERVICE_BITS["title"]
    assert data["group"]["clean_command_mask"] == COMMAND_BITS["admin"]

    dst = Group(id=-9601, title="D")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, data)
    assert dst.clean_service_mask == SERVICE_BITS["photo"] | SERVICE_BITS["title"]
    assert dst.clean_command_mask == COMMAND_BITS["admin"]
