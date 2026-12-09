"""Foydalanuvchi tili — qo'lda tanlangan til ustun, aks holda Telegram language_code."""

from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import normalize_lang
from vectorguard.shared.infrastructure.db.models import User


async def resolve_lang(session: AsyncSession, tg_user: TgUser | None) -> str:
    """Saqlangan til bo'lsa shuni, aks holda Telegram language_code'ni qaytaradi."""
    if tg_user is None:
        return "en"
    user = await session.get(User, tg_user.id)
    if user and user.language:
        return user.language
    return normalize_lang(tg_user.language_code)


async def set_user_lang(session: AsyncSession, user_id: int, language: str) -> None:
    user = await session.get(User, user_id)
    if user is None:
        user = User(id=user_id, language=language)
        session.add(user)
    else:
        user.language = language
    await session.commit()
