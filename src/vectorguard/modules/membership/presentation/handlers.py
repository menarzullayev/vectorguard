"""Bot guruhga qo'shilishi/chiqarilishini kuzatadi (my_chat_member).

Bot admin/a'zo bo'lganda Group yaratiladi va kim qo'shgani (owner_user_id)
saqlanadi — shaxsiy paneldagi "mening guruhlarim" ro'yxati uchun.
"""

import contextlib
import logging

from aiogram import Bot, Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.federation.presentation.enforce import enforce_check
from vectorguard.modules.verification.infrastructure.verification import get_pending_by_user
from vectorguard.shared.application.fillings import apply_fillings, build_context
from vectorguard.shared.infrastructure.core.metrics import members_left_total
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.infrastructure.member_actions import ban_member, restrict_member

log = logging.getLogger(__name__)
router = Router(name="membership")

_PRESENT = {"member", "administrator", "creator"}
_ENTERED_FROM = {"left", "kicked", "restricted"}
_LEFT = {"left", "kicked"}


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, bot: Bot, session: AsyncSession) -> None:
    chat = event.chat
    if chat.type not in ("group", "supergroup"):
        return

    new_status = event.new_chat_member.status
    present = new_status in _PRESENT

    group = await session.get(Group, chat.id)
    if group is None:
        group = Group(id=chat.id, title=chat.title or "")
        session.add(group)

    group.title = chat.title or group.title
    group.bot_present = present
    # Botni qo'shgan/promote qilgan odamni egasi sifatida belgilaymiz (bir marta)
    if present and group.owner_user_id is None and event.from_user:
        group.owner_user_id = event.from_user.id
    if present:
        with contextlib.suppress(Exception):
            group.member_count = await bot.get_chat_member_count(chat.id)

    await session.commit()

    # Referal kreditlari (guruhi yo'q referrer uchun saqlangan Premium) — yangi guruhga
    if present and group.owner_user_id is not None:
        from vectorguard.shared.infrastructure.growth import apply_premium_credit

        await apply_premium_credit(session, group.owner_user_id, group)
    log.info(
        "my_chat_member chat=%s status=%s present=%s owner=%s",
        chat.id,
        new_status,
        present,
        group.owner_user_id,
    )

    # A1 - avto-setup: botni qoshgan/admin qilgan odamga shaxsiy sozlash xabari.
    old_status = event.old_chat_member.status
    became_admin = new_status == "administrator" and old_status != "administrator"
    just_added_member = old_status not in _PRESENT and new_status == "member"
    if event.from_user is not None and (became_admin or just_added_member):
        await _notify_setup(
            bot,
            chat.id,
            chat.title or "",
            event.from_user.id,
            event.from_user.language_code,
            admin=became_admin,
        )


async def _notify_setup(
    bot: Bot,
    group_id: int,
    title: str,
    owner_id: int,
    language_code: str | None,
    admin: bool,
) -> None:
    """Botni qoshgan adminga shaxsiy sozlash xabari (A1).

    DM yopiq bolsa (admin botni /start qilmagan) - guruhga qisqa ishora yuboriladi."""
    import html as _html

    from vectorguard.i18n import normalize_lang, t
    from vectorguard.modules.setup_health.application.setup_health import has_critical, render
    from vectorguard.modules.setup_health.presentation.checks import check_group
    from vectorguard.shared.domain.growth import add_to_group_url
    from vectorguard.shared.presentation.keyboards import setup_dm_keyboard

    lang = normalize_lang(language_code)
    safe_title = _html.escape(title)
    key = "setup_dm_admin" if admin else "setup_dm_member"
    text = t(key, lang, title=safe_title)
    kb = setup_dm_keyboard(group_id, lang) if admin else None
    # G2-B: qo'shilgan zahoti sozlama tekshiruvi — huquqsiz bot jim qolmasin.
    checklist = ""
    critical = False
    with contextlib.suppress(Exception):
        checks = await check_group(bot, group_id)
        critical = has_critical(checks)
        me = await bot.me()
        checklist = render(checks, lang, title, add_to_group_url(me.username or "", "fix"))
    if checklist:
        text = f"{text}\n\n{checklist}"
    from vectorguard.shared.infrastructure.core.metrics import onboarding_total

    try:
        await bot.send_message(owner_id, text, reply_markup=kb, parse_mode="HTML")
        onboarding_total.labels(stage="dm_sent").inc()
    except Exception:
        onboarding_total.labels(stage="dm_failed").inc()
        hint = t("setup_group_hint", lang)
        if critical and checklist:
            hint = f"{hint}\n\n{checklist}"
        with contextlib.suppress(Exception):
            await bot.send_message(group_id, hint, parse_mode="HTML")


@router.chat_member()
async def on_chat_member(event: ChatMemberUpdated, bot: Bot, session: AsyncSession) -> None:
    """Yangi a'zo kirganda — agar pending join request bo'lsa, slider o'tmaguncha mute.

    Telegram guard bot flow query_id 10s da expire bo'lib default approve qiladi.
    Shuning uchun kirgan zahoti restrict qilamiz; slider o'tsa verify unrestrict qiladi,
    o'tmasa timeout sweep kick qiladi.
    """
    if event.chat.type not in ("group", "supergroup"):
        return
    old = event.old_chat_member.status
    new = event.new_chat_member.status
    # A'zolar dinamikasi: chiqib ketish (analytics/Grafana uchun) + xayrlashuv (W5)
    if old in _PRESENT and new in _LEFT and not event.new_chat_member.user.is_bot:
        members_left_total.inc()
        group = await session.get(Group, event.chat.id)
        if group and group.goodbye_enabled and group.goodbye_text:
            u = event.new_chat_member.user
            ctx = build_context(
                first=u.first_name,
                last=u.last_name,
                username=u.username,
                user_id=u.id,
                chat_title=event.chat.title or "",
            )
            with contextlib.suppress(Exception):
                await bot.send_message(event.chat.id, apply_fillings(group.goodbye_text, ctx))
    if not (new in _PRESENT and old in _ENTERED_FROM):
        return

    user_id = event.new_chat_member.user.id
    if event.new_chat_member.user.is_bot:
        return

    # Federatsiya bani (fban) — fbanlangan a'zo kirsa darhol ban qilamiz. W6.
    if await enforce_check(session, event.chat.id, user_id) is not None:
        await ban_member(bot.id, event.chat.id, user_id)
        log.info("fedban enforce: banned user=%s group=%s on join", user_id, event.chat.id)
        return

    req = await get_pending_by_user(session, group_id=event.chat.id, user_id=user_id)
    if req is None:
        # Ochiq kirish (join request'siz) — guruh ichidagi captcha (G2-A).
        from vectorguard.modules.open_captcha.presentation.captcha import maybe_challenge

        await maybe_challenge(event, bot, session)
        return
    if req.source == "dm":
        # DM oqimida Telegram default approve QILMAYDI — kirgan bo'lsa, uni admin qo'lda
        # tasdiqlagan. Admin qarorini hurmat qilamiz: mute yo'q, so'rov yopiladi.
        from datetime import UTC, datetime

        req.status = "admin_approved"
        req.resolved_at = datetime.now(UTC)
        await session.commit()
        log.info("admin approved DM request user=%s group=%s", user_id, event.chat.id)
        return

    ok = await restrict_member(bot.id, event.chat.id, user_id, can_send=False)
    log.info("entry restrict user=%s group=%s ok=%s (pending verify)", user_id, event.chat.id, ok)
