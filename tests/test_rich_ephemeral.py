"""Rich jadval (escaping) va ephemeral/rich javob fallback zanjiri."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message
from aiogram.types import User as TgUser

from vectorguard.shared.presentation.ephemeral import reply_private
from vectorguard.shared.presentation.rich import esc, reply_rich, table, tg_time


def _msg(chat_type: str = "supergroup") -> Message:
    m = Message.model_construct(
        message_id=10,
        date=datetime.now(UTC),
        chat=Chat(id=-5, type=chat_type),
        from_user=TgUser(id=7, is_bot=False, first_name="A"),
    )
    bot = AsyncMock()
    object.__setattr__(m, "_bot", bot)
    object.__setattr__(m, "reply", AsyncMock())
    object.__setattr__(m, "answer", AsyncMock())
    return m


def test_table_cells_are_escaped_by_caller():
    html_ = table(["A", "B"], [(esc("<script>"), esc("x&y"))], caption="c")
    assert "<script>" not in html_ and "&lt;script&gt;" in html_ and "x&amp;y" in html_
    assert html_.startswith("<table bordered striped compact><caption>c</caption>")


def test_tg_time_uses_unix_and_short_format():
    dt = datetime(2026, 11, 27, 7, 0, tzinfo=UTC)
    assert f'unix="{int(dt.timestamp())}" format="dt"' in tg_time(dt)
    assert tg_time(None) == "—"


async def test_reply_private_sends_ephemeral_to_sender():
    m = _msg()
    await reply_private(m, "hi")
    kw = m.bot.send_message.await_args.kwargs
    assert kw["ephemeral_message_parameters"].receiver_user_id == 7
    m.reply.assert_not_awaited()


async def test_reply_private_falls_back_to_public_reply():
    m = _msg()
    m.bot.send_message.side_effect = RuntimeError("no ephemeral")
    await reply_private(m, "hi")
    m.reply.assert_awaited_once_with("hi")


async def test_reply_private_in_dm_is_plain_reply():
    m = _msg("private")
    await reply_private(m, "hi")
    m.reply.assert_awaited_once_with("hi")
    m.bot.send_message.assert_not_awaited()


async def test_reply_rich_ephemeral_in_group():
    m = _msg()
    await reply_rich(m, "<b>x</b>", "fallback")
    kw = m.bot.send_rich_message.await_args.kwargs
    assert kw["ephemeral_message_parameters"].receiver_user_id == 7
    assert kw["rich_message"].html == "<b>x</b>"


async def test_reply_rich_falls_back_to_plain_text():
    m = _msg()
    m.bot.send_rich_message.side_effect = RuntimeError("rich unsupported")
    await reply_rich(m, "<b>x</b>", "fallback")
    # rich ikki marta (reply bilan / reply'siz) rad etildi → oddiy ephemeral matn
    assert m.bot.send_rich_message.await_count == 2
    assert m.bot.send_message.await_args.args[1] == "fallback"


async def test_reply_rich_public_when_not_private():
    m = _msg()
    await reply_rich(m, "<b>x</b>", "fallback", private=False)
    kw = m.bot.send_rich_message.await_args.kwargs
    assert "ephemeral_message_parameters" not in kw
