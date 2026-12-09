"""G6 guest mode: "Bu reklamami?" — baho, jazosiz, 'guruhimni himoyalash' tugmasi (ref=guest)."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message, MessageEntity
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.guest.presentation import handlers as guest
from vectorguard.shared.presentation.activity import classify

AD = (
    "🔥 SOTILADI! Arzon narxda akkauntlar 💰\n✅ Kafolat beriladi\n✅ Tez yetkazib berish\n"
    "✅ Chegirma 30%\n💵 Narxi: 50 000 so'm\n👉 Buyurtma uchun lichkaga yozing: @shop_uz\n"
    "https://shop-sale.example/sale"
)
U = TgUser(id=5, is_bot=False, first_name="U", language_code="uz")


def _msg(reply_text: str | None) -> Message:
    target = None
    if reply_text is not None:
        target = Message.model_construct(
            message_id=1,
            date=datetime.now(UTC),
            chat=Chat(id=-9, type="supergroup"),
            text=reply_text,
            entities=[MessageEntity(type="url", offset=0, length=5)],
        )
    return Message.model_construct(
        message_id=2,
        date=datetime.now(UTC),
        chat=Chat(id=-9, type="supergroup"),
        from_user=U,
        text="@joinentrybot",
        guest_query_id="gq1",
        reply_to_message=target,
    )


def _bot() -> AsyncMock:
    bot = AsyncMock()
    bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    return bot


async def test_guest_rates_ad_without_punishing(session: AsyncSession):
    guest._model_cache = None
    bot = _bot()

    await guest.guest_ad_check(_msg(AD), bot, session)

    kw = bot.answer_guest_query.await_args.kwargs
    assert kw["guest_query_id"] == "gq1"
    body = kw["result"].input_message_content.message_text
    assert "Ehtimol reklama" in body and "Taxminiy baho" in body
    url = kw["result"].reply_markup.inline_keyboard[0][0].url
    assert "startgroup=guest" in url
    bot.delete_message.assert_not_called()
    bot.restrict_chat_member.assert_not_called()


async def test_guest_usage_without_reply(session: AsyncSession):
    bot = _bot()
    await guest.guest_ad_check(_msg(None), bot, session)
    body = bot.answer_guest_query.await_args.kwargs["result"].input_message_content.message_text
    assert "reply" in body


async def test_guest_clean_message_not_flagged(session: AsyncSession):
    bot = _bot()
    await guest.guest_ad_check(
        _msg("Salom hammaga, bugungi darsdagi integral misolini kim tushuntirib bera oladi?"),
        bot,
        session,
    )
    body = bot.answer_guest_query.await_args.kwargs["result"].input_message_content.message_text
    assert "Reklamaga o'xshamaydi" in body


def test_guest_counts_as_activity():
    from aiogram.types import Update

    hit = classify(Update.model_construct(update_id=1, guest_message=_msg(AD)))
    assert hit is not None and hit[1] == "guest"
