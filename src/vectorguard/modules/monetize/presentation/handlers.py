"""W8 — Monetizatsiya: tier ko'rish/upgrade, Telegram Stars to'lov, clone (premium)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestManagedBot,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.clone.infrastructure.clone import provision_clone
from vectorguard.shared.domain.tiers import STAR_PRICES, TIER_LIMITS, effective_tier
from vectorguard.shared.domain.time import as_utc
from vectorguard.shared.infrastructure.db.models import Group, Payment
from vectorguard.shared.infrastructure.moderation_helpers import _GROUP, _ensure_group, _lang
from vectorguard.shared.infrastructure.user_lang import resolve_lang
from vectorguard.shared.presentation.menu import setup_commands
from vectorguard.shared.presentation.moderation_helpers import _guard

log = logging.getLogger(__name__)
router = Router(name="monetize")

_SUB_DAYS = 30
_TIER_RANK = {"free": 0, "core": 1, "premium": 2}


@router.message(Command("subscription"))
async def cmd_subscription(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    group = await session.get(Group, msg.chat.id)
    tier = effective_tier(group)
    lim = TIER_LIMITS[tier]
    until = "—"
    if group and group.tier_until and tier != "free":
        until = group.tier_until.strftime("%Y-%m-%d")
    await msg.answer(
        t(
            "subscription",
            lang,
            tier=tier.upper(),
            until=until,
            blocklist=lim["blocklist"],
            filters=lim["filters"],
            locks=lim["locks"],
        )
    )


def _upgrade_kb(lang: str) -> InlineKeyboardMarkup:
    from vectorguard.shared.domain.emoji import icon

    rows = [
        [
            InlineKeyboardButton(
                text=f"Core — {STAR_PRICES['core']} Stars/oy",
                callback_data="buy:core",
                icon_custom_emoji_id=icon("star"),  # animatsion (⭐ matn o'rniga)
            )
        ],
        [
            InlineKeyboardButton(
                text=f"Premium — {STAR_PRICES['premium']} Stars/oy",
                callback_data="buy:premium",
                icon_custom_emoji_id=icon("gem"),
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Command("upgrade"))
async def cmd_upgrade(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    await msg.answer(t("upgrade_intro", lang), reply_markup=_upgrade_kb(lang))


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    # reason: callback data is Optional; the filter sets it
    tier = query.data.split(":", 1)[1]  # type: ignore[union-attr]
    lang = await resolve_lang(session, query.from_user)
    if tier not in STAR_PRICES or not isinstance(query.message, Message):
        await query.answer()
        return
    chat_id = query.message.chat.id
    price = STAR_PRICES[tier]
    # Stars invoice: currency=XTR, provider_token bo'sh. payload = tier:chat_id.
    await bot.send_invoice(
        chat_id=chat_id,
        title=t("invoice_title", lang, tier=tier.upper()),
        description=t("invoice_desc", lang, tier=tier.upper(), days=_SUB_DAYS),
        payload=f"{tier}:{chat_id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{tier.upper()} {_SUB_DAYS}d", amount=price)],
    )
    await query.answer()


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery, bot: Bot) -> None:
    # Stars to'lovlarini doim tasdiqlaymiz (ichki payload ishonchli).
    await bot.answer_pre_checkout_query(query.id, ok=True)


@router.message(F.successful_payment)
async def on_paid(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    sp = msg.successful_payment
    if sp is None:
        return
    payload = sp.invoice_payload or ""
    tier, _, cid = payload.partition(":")
    try:
        chat_id = int(cid)
    except ValueError:
        chat_id = msg.chat.id
    if tier not in STAR_PRICES:
        return
    # Defense: to'langan summa tarif narxidan kam bo'lsa — grant qilmaymiz (Telegram odatda
    # invoice summasini kafolatlaydi, lekin ehtiyot chorasi).
    if sp.total_amount < STAR_PRICES[tier]:
        log.warning("underpaid: chat=%s tier=%s paid=%s", chat_id, tier, sp.total_amount)
        return

    # Idempotentlik: qayta yetkazilgan successful_payment IKKINCHI marta tarif bermasin.
    charge_id = getattr(sp, "telegram_payment_charge_id", None) or ""
    if charge_id:
        dup = await session.execute(select(Payment).where(Payment.charge_id == charge_id))
        if dup.scalar_one_or_none() is not None:
            log.info("duplicate payment ignored charge=%s chat=%s", charge_id, chat_id)
            return

    group = (
        await _ensure_group(session, msg)
        if chat_id == msg.chat.id
        else await session.get(Group, chat_id)
    )
    if group is None:
        return
    # Muddatni uzaytiramiz (mavjud tier davom etsa qo'shiladi). SQLite naive → UTC-aware.
    until = as_utc(group.tier_until)
    now = datetime.now(UTC)
    # Tier-downgrade himoyasi: FAOL yuqoriroq tarif (masalan premium) ustiga arzonroq
    # (core) to'lansa — tarifni PASAYTIRMAYMIZ, faqat muddatni uzaytiramiz.
    active_higher = (
        until is not None
        and until > now
        and _TIER_RANK.get(group.tier, 0) > _TIER_RANK.get(tier, 0)
    )
    if not active_higher:
        group.tier = tier
    base = until if (until is not None and until > now) else now
    group.tier_until = base + timedelta(days=_SUB_DAYS)
    # Ledger yozuvi (refund + audit uchun)
    if charge_id and msg.from_user is not None:
        session.add(
            Payment(
                charge_id=charge_id,
                user_id=msg.from_user.id,
                group_id=chat_id,
                tier=tier,
                amount_stars=sp.total_amount,
            )
        )
    await session.commit()
    log.info(
        "tier granted chat=%s tier=%s until=%s charge=%s",
        chat_id,
        group.tier,
        group.tier_until,
        charge_id,
    )
    await msg.answer(
        t("paid_ok", lang, tier=tier.upper(), until=group.tier_until.strftime("%Y-%m-%d"))
    )


@router.message(Command("starbalance"))
async def cmd_starbalance(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """ROOT: botning Telegram Stars balansi (monetizatsiya ops)."""
    if msg.from_user is None or msg.from_user.id not in settings.root_admins:
        return
    lang = await resolve_lang(session, msg.from_user)
    bal = await bot.get_my_star_balance()
    await msg.answer(t("starbalance", lang, amount=bal.amount))


@router.message(Command("refundstar"))
async def cmd_refundstar(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """ROOT: Stars to'lovini qaytarish — /refundstar <charge_id> (ledger + refundStarPayment)."""
    if msg.from_user is None or msg.from_user.id not in settings.root_admins:
        return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer("Foydalanish: /refundstar <charge_id>")
        return
    charge_id = parts[1].strip()
    pay = (
        await session.execute(select(Payment).where(Payment.charge_id == charge_id))
    ).scalar_one_or_none()
    if pay is None:
        await msg.answer("❌ Bunday charge_id topilmadi.")
        return
    if pay.refunded:
        await msg.answer("ℹ️ Bu to'lov allaqachon qaytarilgan.")
        return
    try:
        await bot.refund_star_payment(user_id=pay.user_id, telegram_payment_charge_id=charge_id)
    except TelegramAPIError as e:
        await msg.answer(f"❌ Refund xatosi: {type(e).__name__}")
        return
    pay.refunded = True
    await session.commit()
    await msg.answer(f"✅ {pay.amount_stars} Stars qaytarildi (user {pay.user_id}).")


async def _can_clone(session: AsyncSession, user_id: int) -> bool:
    """Klon huquqi: ROOT admin YOKI kamida bitta Premium guruh egasi."""
    if user_id in settings.root_admins:
        return True
    groups = (
        (await session.execute(select(Group).where(Group.owner_user_id == user_id))).scalars().all()
    )
    return any(effective_tier(g) == "premium" for g in groups)


@router.message(Command("clone"))
async def cmd_clone(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if msg.from_user is None:
        return
    lang = await resolve_lang(session, msg.from_user)
    # Guruhda: premium tekshiruv + DM'ga yo'naltirish (klon sozlash DM'da)
    if msg.chat.type in _GROUP:
        g = await _guard(msg, bot, session)
        if g is None:
            return
        group = await session.get(Group, msg.chat.id)
        if effective_tier(group) != "premium":
            await msg.answer(t("clone_premium_only", lang))
            return
        await msg.answer(t("clone_dm_setup", lang))
        return
    # Shaxsiy chat: huquq → managed-bot so'rov tugmasi (Bot API 9.6/10.0)
    if not await _can_clone(session, msg.from_user.id):
        await msg.answer(t("clone_not_allowed", lang))
        return
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text=t("btn_clone_request", lang),
                    request_managed_bot=KeyboardButtonRequestManagedBot(
                        request_id=1,
                        suggested_name="VectorGuard",
                    ),
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await msg.answer(t("clone_request", lang), reply_markup=kb)


@router.message(F.managed_bot_created)
async def on_managed_bot_created(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Foydalanuvchi managed bot yaratdi → token olib klon sifatida provisioning qilamiz."""
    if msg.from_user is None or msg.managed_bot_created is None:
        return
    lang = await resolve_lang(session, msg.from_user)
    remove = ReplyKeyboardRemove()
    if not await _can_clone(session, msg.from_user.id):
        await msg.answer(t("clone_not_allowed", lang), reply_markup=remove)
        return
    bot_user = msg.managed_bot_created.bot_user
    try:
        token = await bot.get_managed_bot_token(user_id=bot_user.id)
        _clone, activated = await provision_clone(
            session, token, msg.from_user.id, bot_user.username, set_menu=setup_commands
        )
    except TelegramAPIError:
        log.warning("clone getManagedBotToken failed for %s", bot_user.id)
        await msg.answer(t("clone_failed", lang), reply_markup=remove)
        return
    except Exception:
        log.exception("clone provisioning failed")
        await msg.answer(t("clone_failed", lang), reply_markup=remove)
        return
    key = "clone_done" if activated else "clone_pending"
    await msg.answer(
        t(key, lang, username=bot_user.username or bot_user.id),
        reply_markup=remove,
    )
