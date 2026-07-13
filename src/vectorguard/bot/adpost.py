"""Reklama posti — Business Bot `.ad` handleri ega nomidan yuboradi (banner + rich caption).

Banner `webapp/banner.png` (public route ham shu fayl). Caption custom (animatsion) emoji
bilan — bot egasi Premium bo'lgani uchun on-behalf'da ham render bo'ladi (Bot API 9.4).
Uzunlik Premium caption limiti (4096)dan past.
"""

from __future__ import annotations

import pathlib

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

BANNER = pathlib.Path(__file__).parent.parent / "webapp" / "banner.png"

# Aloqa tugmasi — business on-behalf sendда ham ishlaydi (empirik tasdiqlangan).
AD_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="✍️ Bog'lanish — @menarzullayev", url="https://t.me/menarzullayev"),
]])


def _e(eid: str, ch: str) -> str:
    return f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>'


# To'liq reklama matni (custom emoji bilan). Bir manba — o'zgartirish shu yerda.
AD_CAPTION = (
    f"<b>{_e('5994750571041525522', '👋')} Assalomu alaykum, hurmatli tadbirkor!</b>\n\n"
    "Bugungi kunda ko'plab bizneslarda vaqtni behuda sarflaydigan, qo'lda bajariladigan "
    "jarayonlar hali ham saqlanib qolgan. Natijada ish sekinlashadi, xatolar ko'payadi "
    "va nazorat qiyinlashadi.\n\n"
    f"<b>{_e('5873121512445187130', '❓')} Sizda ham shu holatlar bormi?</b>\n"
    f"{_e('5451732530048802485', '⏳')} Takroriy, ko'p vaqt oladigan vazifalar\n"
    f"{_e('5881702736843511327', '⚠️')} Inson omili sababli xatolar\n"
    f"{_e('5985833664884250583', '📱')} Tarqoq, yo'qolayotgan buyurtmalar\n"
    f"{_e('5877485980901971030', '📊')} Qo'lda hisob-kitob va hisobot\n"
    f"{_e('5258513401784573443', '👥')} Mijozlar bazasini boshqarish qiyin\n"
    f"{_e('5190498849440931467', '👨‍💻')} Xodimlarni nazorat qilish qiyin\n\n"
    f"<b>{_e('5988023995125993550', '🛠')} Biz ishlab chiqadigan yechimlar:</b>\n"
    f"{_e('5258093637450866522', '🤖')} Telegram botlar\n"
    f"{_e('5879585266426973039', '🌐')} Web platforma va saytlar\n"
    f"{_e('5985833664884250583', '📱')} Android / iOS ilovalar\n"
    f"{_e('5258260149037965799', '💼')} CRM va biznes tizimlari\n"
    f"{_e('5264746606216904351', '🏭')} Ombor · savdo · ishlab chiqarish avtomatlashtirish\n"
    f"{_e('5237799019329105246', '🧠')} Sun'iy intellekt (AI) yechimlar\n"
    f"{_e('5258391025281408576', '📈')} Dashboard · analitika · hisobotlar\n"
    f"{_e('5877465816030515018', '🔗')} API integratsiyalari\n\n"
    f"<b>{_e('5258216851472654189', '💡')} Tayyor qolip emas</b> — aynan sizning biznes "
    "jarayoningizga mos yechim ishlab chiqamiz.\n\n"
    f"<b>{_e('5472164874886846699', '✨')} Aloqa:</b> @menarzullayev"
)


async def send_ad(bot: Bot, chat_id: int, business_connection_id: str) -> None:
    """Reklamani (banner + caption) EGA nomidan (business_connection_id) yuboradi."""
    await bot.send_photo(
        chat_id=chat_id,
        photo=FSInputFile(BANNER),
        caption=AD_CAPTION,
        parse_mode=ParseMode.HTML,
        business_connection_id=business_connection_id,
        reply_markup=AD_KEYBOARD,
    )
