"""Guest mode (Bot API 10.0) — "Bu reklamami?" (qaror G6).

Istalgan chatda xabarga reply qilib @bot deb chaqirilsa, o'sha xabar antiad dvigatelida
baholanadi. Bot u chatda a'zo emas, shuning uchun hech qanday jazo YO'Q — faqat taxminiy baho
va "guruhingizni himoyalang" tugmasi (ref=guest).
"""

from __future__ import annotations

import html
import logging
import time

from aiogram import Bot, Router
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Message,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import normalize_lang, t
from vectorguard.modules.antiad.domain import antiad as engine
from vectorguard.shared.application.growth import add_to_group_url
from vectorguard.shared.infrastructure.db.models import SpamSample

log = logging.getLogger(__name__)
router = Router(name="guest")

_MODEL_TTL = 600.0
_model_cache: tuple[float, engine.AdModel | None] | None = None
_LINKS = {"url", "text_link"}


async def _model(session: AsyncSession) -> engine.AdModel | None:
    """Barcha admin namunalaridan (global + guruhlar) o'qitilgan model, 10 daqiqa kesh."""
    global _model_cache
    now = time.monotonic()
    if _model_cache is not None and now - _model_cache[0] < _MODEL_TTL:
        return _model_cache[1]
    rows = (await session.execute(select(SpamSample.text, SpamSample.is_spam))).all()
    model = engine.train([(txt, bool(sp)) for txt, sp in rows])
    _model_cache = (now, model)
    return model


def _meta(msg: Message) -> engine.Meta:
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    return engine.Meta(
        links=sum(1 for e in ents if e.type in _LINKS),
        mentions=sum(1 for e in ents if e.type == "mention"),
        forwarded=bool(msg.forward_origin),
        has_keyboard=msg.reply_markup is not None,
        is_new_member=False,  # begona chatda a'zolik tarixini bilmaymiz
    )


def render(verdict: engine.Verdict, lang: str) -> str:
    key = "guest_ad_yes" if verdict.score >= engine.DEFAULT_THRESHOLD else "guest_ad_no"
    reasons = ", ".join(r for r in verdict.reasons if r) or "—"
    return (
        t(key, lang, score=verdict.score, reasons=html.escape(reasons))
        + "\n\n"
        + t("guest_disclaimer", lang)
    )


@router.guest_message()
async def guest_ad_check(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if not msg.guest_query_id:
        return
    lang = normalize_lang(msg.from_user.language_code if msg.from_user else None)
    target = msg.reply_to_message
    text = (target.text or target.caption or "") if target is not None else ""
    if target is None or not text.strip():
        body = t("guest_usage", lang)
    else:
        body = render(engine.evaluate(text, _meta(target), await _model(session)), lang)
    me = await bot.me()
    kb = None
    if me.username:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=t("btn_guest_protect", lang),
                        url=add_to_group_url(me.username, "guest"),
                    )
                ]
            ]
        )
    result = InlineQueryResultArticle(
        id="adcheck",
        title=t("guest_title", lang),
        input_message_content=InputTextMessageContent(message_text=body, parse_mode="HTML"),
        reply_markup=kb,
    )
    try:
        await bot.answer_guest_query(guest_query_id=msg.guest_query_id, result=result)
    except Exception:
        log.warning("answer_guest_query failed", exc_info=True)
