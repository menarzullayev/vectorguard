"""W6 — Federation service (enforce/admin/stats) + fban command flow."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.federation.infrastructure.federation import (
    fed_stats,
    get_chat_fed,
    is_fed_admin,
)
from vectorguard.modules.federation.presentation.enforce import enforce_check
from vectorguard.modules.federation.presentation.handlers import cmd_fban, cmd_newfed
from vectorguard.shared.infrastructure.db.models import (
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
)

# ── enforce_check ─────────────────────────────────────────────────────────────


async def test_enforce_own_fed_ban(session: AsyncSession):
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    session.add(FedBan(fed_id="f1", user_id=42, reason="spam", banned_by=1))
    await session.commit()
    assert await enforce_check(session, -100, 42) == ("F", "spam")
    assert await enforce_check(session, -100, 99) is None  # banlanmagan
    assert await enforce_check(session, -999, 42) is None  # chat fedda emas


async def test_enforce_subscribed_fed(session: AsyncSession):
    session.add(Federation(id="f1", name="F1", owner_user_id=1))
    session.add(Federation(id="f2", name="F2", owner_user_id=2))
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    session.add(FedSub(fed_id="f1", target_fed_id="f2"))
    session.add(FedBan(fed_id="f2", user_id=42, reason="x", banned_by=2))
    await session.commit()
    # o'z fedida yo'q, lekin obuna fedida bor → banlangan
    assert await enforce_check(session, -100, 42) == ("F2", "x")


# ── is_fed_admin / stats ──────────────────────────────────────────────────────


async def test_is_fed_admin(session: AsyncSession):
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedAdmin(fed_id="f1", user_id=5))
    await session.commit()
    assert await is_fed_admin(session, "f1", 1) is True  # ega
    assert await is_fed_admin(session, "f1", 5) is True  # admin
    assert await is_fed_admin(session, "f1", 9) is False


async def test_fed_stats(session: AsyncSession):
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedChat(chat_id=-1, fed_id="f1"))
    session.add(FedChat(chat_id=-2, fed_id="f1"))
    session.add(FedBan(fed_id="f1", user_id=9, banned_by=1))
    await session.commit()
    assert await fed_stats(session, "f1") == (2, 1, 0)


# ── command flows ─────────────────────────────────────────────────────────────


def _msg(cid, text, uid=1, ctype="supergroup"):
    return SimpleNamespace(
        chat=SimpleNamespace(id=cid, type=ctype, title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="U"),
        text=text,
        reply_to_message=None,
        answer=AsyncMock(),
        message_id=1,
    )


async def test_cmd_newfed_creates(session: AsyncSession, mock_bot: AsyncMock):
    msg = _msg(1, "/newfed My Fed", ctype="private")
    await cmd_newfed(msg, session)
    feds = (await session.execute(select(Federation))).scalars().all()
    assert len(feds) == 1 and feds[0].name == "My Fed" and feds[0].owner_user_id == 1


async def test_cmd_fban_flow(session: AsyncSession, mock_bot: AsyncMock):
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    await session.commit()
    mock_bot.id = TEST_BOT_ID
    msg = _msg(-100, "/fban 42 spammer", uid=1)  # caller=owner (fed admin)
    await cmd_fban(msg, mock_bot, session)
    row = (await session.execute(select(FedBan).where(FedBan.fed_id == "f1"))).scalars().first()
    assert row is not None and row.user_id == 42 and row.reason == "spammer"
    mock_bot.ban_chat_member.assert_awaited_once()
    # endi u chat fedida enforce bo'ladi
    assert await get_chat_fed(session, -100) == "f1"
    assert await enforce_check(session, -100, 42) == ("F", "spammer")


async def test_newfed_escapes_html(session: AsyncSession, mock_bot: AsyncMock):
    """W6 HIGH regressiya: fed nomidagi HTML escape qilinadi (injection/crash yo'q)."""
    msg = _msg(1, "/newfed <b>evil</b>", ctype="private")
    await cmd_newfed(msg, session)
    sent = msg.answer.await_args.args[0]
    assert "&lt;b&gt;evil" in sent and "<b>evil</b>" not in sent


async def test_fban_bans_all_fed_chats(session: AsyncSession, mock_bot: AsyncMock):
    """W6 MED regressiya: /fban fed'ning BARCHA chatlarida ban qiladi (retroaktiv)."""
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    session.add(FedChat(chat_id=-200, fed_id="f1"))
    await session.commit()
    mock_bot.id = TEST_BOT_ID
    msg = _msg(-100, "/fban 42 spam", uid=1)
    await cmd_fban(msg, mock_bot, session)
    banned_chats = {c.kwargs.get("chat_id") for c in mock_bot.ban_chat_member.await_args_list}
    assert banned_chats == {-100, -200}  # ikkala fed chatida ham ban


async def test_cmd_fban_rejects_non_admin(session: AsyncSession, mock_bot: AsyncMock):
    session.add(Federation(id="f1", name="F", owner_user_id=1))
    session.add(FedChat(chat_id=-100, fed_id="f1"))
    await session.commit()
    mock_bot.id = TEST_BOT_ID
    msg = _msg(-100, "/fban 42", uid=777)  # caller emas ega/admin
    await cmd_fban(msg, mock_bot, session)
    rows = (await session.execute(select(FedBan))).scalars().all()
    assert rows == []  # fban qilinmadi
    mock_bot.ban_chat_member.assert_not_awaited()
