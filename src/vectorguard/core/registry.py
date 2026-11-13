"""Bot registry — bot_id → Bot. Webhook va verify oqimi uchun yagona manba."""

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from vectorguard.config import settings
from vectorguard.core.telegram_resilience import resilient_middleware

_bots: dict[int, Bot] = {}

# Webhook allowed_updates — asosiy botlar va klonlar uchun BIR XIL (yagona manba).
ALLOWED_UPDATES: list[str] = [
    "message",
    "chat_join_request",
    "callback_query",
    "my_chat_member",
    "chat_member",
    "pre_checkout_query",  # W8 — Stars to'lovi uchun majburiy
    "business_connection",  # Business Bot — ulanishni saqlash (.ad handler)
    "business_message",     # Business Bot — ega `.ad` yozganini ushlash
    "widget_query",        # Bot API 10.4 — interaktiv widget dashboard (C1)
]


def register_bot(token: str) -> Bot:
    """Bitta tokendan Bot yaratadi (resilient middleware) va registry'ga qo'shadi.

    Idempotent: bir xil token → o'sha Bot. Token AYLANTIRILGAN bo'lsa (managed bot
    token rotation) — eskisini almashtiradi (aks holda bekor qilingan token qoladi).
    """
    bot_id = int(token.split(":", 1)[0])
    existing = _bots.get(bot_id)
    if existing is not None and existing.token == token:
        return existing
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware.register(resilient_middleware)
    _bots[bot_id] = bot  # yangi token bo'lsa eski yozuvni almashtiradi
    return bot


def build_bots() -> dict[int, Bot]:
    """Sozlangan barcha tokenlardan Bot obyektlarini yaratadi (bir marta)."""
    if _bots:
        return _bots
    for token in settings.bot_tokens:
        register_bot(token)
    return _bots


def get_bot(bot_id: int) -> Bot | None:
    return _bots.get(bot_id)


def all_bots() -> list[Bot]:
    return list(_bots.values())


async def close_bots() -> None:
    for bot in _bots.values():
        await bot.session.close()
    _bots.clear()
