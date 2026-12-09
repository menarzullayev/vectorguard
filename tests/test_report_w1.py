"""W1 report (@admin tag) — filters.scan() ichida, content-filter bypass YO'Q.

Verify workflow topgan HIGH bug regressiyasi: @admin tag'i blacklist/link
skanerini yutib yubormasligi (blacklist AVVAL ishlashi) kerak.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.filters.presentation.handlers import filter_cache, scan
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import BlacklistWord, Group, ReportAdmin


def _adm(uid: int, is_bot: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        user=SimpleNamespace(id=uid, is_bot=is_bot, full_name=f"A{uid}"),
        status="administrator",
    )


def _msg(cid: int, text: str, uid: int, name: str = "U") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        caption=None,
        document=None,
        entities=None,
        caption_entities=None,
        chat=SimpleNamespace(id=cid),
        from_user=SimpleNamespace(id=uid, full_name=name, language_code="en", username=None),
        message_id=5,
        reply_to_message=None,
        reply=AsyncMock(),
        answer=AsyncMock(),
    )


async def test_blacklist_runs_before_report_no_bypass(session: AsyncSession, mock_bot: AsyncMock):
    """'@admins <blacklisted>' → o'chiriladi; report'ga YETMAYDI (bypass yopiq)."""
    cid = -8003
    session.add(Group(id=cid, title="T"))
    session.add(BlacklistWord(group_id=cid, word="spam"))
    await session.commit()
    filter_cache.invalidate(cid)
    admin_cache._cache.pop(cid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[_adm(100)])

    msg = _msg(cid, "@admins buy spam now", uid=1)
    await scan(msg, mock_bot, session)

    mock_bot.delete_message.assert_awaited_once()  # blocklist o'chirdi (report'dan OLDIN)
    msg.reply.assert_not_called()  # report ishga tushmadi (bypass yopiq)


async def test_clean_admin_tag_notifies(session: AsyncSession, mock_bot: AsyncMock):
    cid = -8001
    session.add(ReportAdmin(group_id=cid, user_id=100))
    await session.commit()
    filter_cache.invalidate(cid)
    admin_cache._cache.pop(cid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[_adm(100)])

    # reporter ismida HTML — escape qilinishi shart (injection himoyasi)
    msg = _msg(cid, "@admins please help", uid=1, name="Naughty <b>User")
    await scan(msg, mock_bot, session)

    msg.reply.assert_awaited_once()
    sent = msg.reply.await_args.args[0]
    assert "Naughty &lt;b&gt;User" in sent  # escape qilingan
    assert "<b>User" not in sent  # xom HTML yo'q
    assert "tg://user?id=100" in sent  # admin mention


async def test_admin_tagging_does_not_report(session: AsyncSession, mock_bot: AsyncMock):
    cid = -8002
    filter_cache.invalidate(cid)
    admin_cache._cache.pop(cid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[_adm(1)])  # sender O'ZI admin

    msg = _msg(cid, "@admins hi", uid=1)
    await scan(msg, mock_bot, session)

    msg.reply.assert_not_called()


async def test_non_tag_message_ignored(session: AsyncSession, mock_bot: AsyncMock):
    cid = -8004
    filter_cache.invalidate(cid)
    admin_cache._cache.pop(cid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[_adm(100)])

    msg = _msg(cid, "oddiy xabar @admin_support ga yozing", uid=1)  # username, tag EMAS
    await scan(msg, mock_bot, session)

    msg.reply.assert_not_called()
    mock_bot.get_chat_administrators.assert_not_called()
