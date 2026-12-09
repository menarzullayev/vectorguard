"""W6 — Federations: fed CRUD, fban enforcement, subscriptions, admin, stats.

Fed boshqaruvi (yaratish/o'chirish) DM yoki guruhda; chat-bog'liq (join/fban/sub) guruhda.
"""

from __future__ import annotations

import logging
import uuid

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.federation.application.federation import MAX_SUBS
from vectorguard.modules.federation.infrastructure.federation import (
    fed_stats,
    get_chat_fed,
    is_fed_admin,
)
from vectorguard.modules.moderation.presentation.handlers import (
    _is_admin,
    _lang,
    _mention,
    _resolve,
)
from vectorguard.shared.infrastructure.db.models import (
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
)
from vectorguard.shared.infrastructure.member_actions import ban_member, unban_member

log = logging.getLogger(__name__)
router = Router(name="federation")

_GROUP = ("group", "supergroup")


async def _owns_fed(session: AsyncSession, fed_id: str, user_id: int) -> Federation | None:
    fed = await session.get(Federation, fed_id)
    return fed if fed and fed.owner_user_id == user_id else None


# ── Fed CRUD ──────────────────────────────────────────────────────────────────


@router.message(Command("newfed"))
async def cmd_newfed(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("newfed_usage", lang))
        return
    fed_id = uuid.uuid4().hex
    name = parts[1][:128]
    session.add(Federation(id=fed_id, name=name, owner_user_id=msg.from_user.id))
    await session.commit()
    await msg.answer(t("newfed_created", lang, name=_esc(name), fid=fed_id))


@router.message(Command("delfed"))
async def cmd_delfed(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer(t("fed_id_usage", lang))
        return
    fed = await _owns_fed(session, parts[1], msg.from_user.id)
    if fed is None:
        await msg.answer(t("fed_not_owner", lang))
        return
    for tbl in (FedChat, FedAdmin, FedBan):
        await session.execute(delete(tbl).where(tbl.fed_id == fed.id))
    # Bu fed'ning obunalari VA boshqa fedlarning UNGA obunasi (orphan) — ikkalasini tozalaymiz.
    await session.execute(
        delete(FedSub).where((FedSub.fed_id == fed.id) | (FedSub.target_fed_id == fed.id))
    )
    await session.delete(fed)
    await session.commit()
    await msg.answer(t("delfed_done", lang))


@router.message(Command("renamefed"))
async def cmd_renamefed(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    parts = (msg.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await msg.answer(t("renamefed_usage", lang))
        return
    fed = await _owns_fed(session, parts[1], msg.from_user.id)
    if fed is None:
        await msg.answer(t("fed_not_owner", lang))
        return
    fed.name = parts[2][:128]
    await session.commit()
    await msg.answer(t("renamefed_done", lang, name=_esc(fed.name)))


@router.message(Command("myfeds"))
async def cmd_myfeds(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    feds = (
        (
            await session.execute(
                select(Federation).where(Federation.owner_user_id == msg.from_user.id)
            )
        )
        .scalars()
        .all()
    )
    if not feds:
        await msg.answer(t("myfeds_empty", lang))
        return
    lines = [f"• <b>{_esc(f.name)}</b> — <code>{f.id}</code>" for f in feds]
    await msg.answer(t("myfeds_list", lang, items="\n".join(lines)))


@router.message(Command("fedinfo"))
async def cmd_fedinfo(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    parts = (msg.text or "").split()
    fed_id = parts[1] if len(parts) > 1 else await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("fed_id_usage", lang))
        return
    fed = await session.get(Federation, fed_id)
    if fed is None:
        await msg.answer(t("fed_not_found", lang))
        return
    chats, bans, subs = await fed_stats(session, fed_id)
    await msg.answer(
        t(
            "fedinfo",
            lang,
            name=_esc(fed.name),
            fid=fed.id,
            owner=fed.owner_user_id,
            chats=chats,
            bans=bans,
            subs=subs,
        )
    )


# ── Chat ↔ Fed ────────────────────────────────────────────────────────────────


async def _group_admin(msg: Message, bot: Bot, lang: str) -> bool:
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return False
    if msg.from_user is None or not await _is_admin(bot, msg.chat.id, msg.from_user.id):
        await msg.answer(t("only_admin", lang))
        return False
    return True


@router.message(Command("joinfed"))
async def cmd_joinfed(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer(t("fed_id_usage", lang))
        return
    fed = await session.get(Federation, parts[1])
    if fed is None:
        await msg.answer(t("fed_not_found", lang))
        return
    existing = await session.get(FedChat, msg.chat.id)
    if existing is not None:
        existing.fed_id = fed.id
    else:
        session.add(FedChat(chat_id=msg.chat.id, fed_id=fed.id))
    await session.commit()
    await msg.answer(t("joinfed_done", lang, name=_esc(fed.name)))


@router.message(Command("leavefed"))
async def cmd_leavefed(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    row = await session.get(FedChat, msg.chat.id)
    if row is not None:
        await session.delete(row)
        await session.commit()
    await msg.answer(t("leavefed_done", lang))


@router.message(Command("chatfed"))
async def cmd_chatfed(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    fed = await session.get(Federation, fed_id)
    await msg.answer(t("chatfed", lang, name=_esc(fed.name if fed else fed_id), fid=fed_id))


# ── Fedban ────────────────────────────────────────────────────────────────────


async def _fed_admin_ctx(msg: Message, bot: Bot, session: AsyncSession, lang: str) -> str | None:
    """Guruh + chat fed'i + caller fed admin — OK bo'lsa fed_id qaytaradi."""
    if msg.chat.type not in _GROUP or msg.from_user is None:
        await msg.answer(t("only_group", lang))
        return None
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return None
    if not await is_fed_admin(session, fed_id, msg.from_user.id):
        await msg.answer(t("fed_not_admin", lang))
        return None
    return fed_id


@router.message(Command("fban"))
async def cmd_fban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await _fed_admin_ctx(msg, bot, session, lang)
    if fed_id is None:
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, reason = tgt
    if await is_fed_admin(session, fed_id, uid):
        await msg.answer(t("fed_cant_admin", lang))
        return
    existing = (
        (
            await session.execute(
                select(FedBan).where(FedBan.fed_id == fed_id, FedBan.user_id == uid)
            )
        )
        .scalars()
        .first()
    )
    if existing is None:
        session.add(
            FedBan(
                fed_id=fed_id,
                user_id=uid,
                reason=reason,
                banned_by=msg.from_user.id if msg.from_user else 0,
            )
        )
        await session.commit()
    # Retroaktiv: fed'ning BARCHA chatlarida ban (mavjud a'zolar ham) — nafaqat joriy chat.
    chat_ids = (
        (await session.execute(select(FedChat.chat_id).where(FedChat.fed_id == fed_id)))
        .scalars()
        .all()
    )
    for cid in chat_ids:
        await ban_member(bot.id, cid, uid)
    await msg.answer(t("fban_done", lang, user=_mention(uid, name)))


@router.message(Command("unfban"))
async def cmd_unfban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await _fed_admin_ctx(msg, bot, session, lang)
    if fed_id is None:
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    await session.execute(delete(FedBan).where(FedBan.fed_id == fed_id, FedBan.user_id == uid))
    await session.commit()
    await unban_member(bot.id, msg.chat.id, uid)
    await msg.answer(t("unfban_done", lang, user=_mention(uid, name)))


@router.message(Command("fbanlist"))
async def cmd_fbanlist(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    n = await session.scalar(
        select(func.count()).select_from(FedBan).where(FedBan.fed_id == fed_id)
    )
    await msg.answer(t("fbanlist", lang, n=n or 0))


@router.message(Command("fbanstat"))
async def cmd_fbanstat(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    row = (
        (
            await session.execute(
                select(FedBan).where(FedBan.fed_id == fed_id, FedBan.user_id == uid)
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        await msg.answer(t("fbanstat_clean", lang, user=_mention(uid, name)))
    else:
        why = _esc(row.reason) if row.reason else "—"
        await msg.answer(t("fbanstat_banned", lang, user=_mention(uid, name), reason=why))


# ── Subscriptions ─────────────────────────────────────────────────────────────


@router.message(Command("subfed"))
async def cmd_subfed(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    if msg.from_user is None or await _owns_fed(session, fed_id, msg.from_user.id) is None:
        await msg.answer(t("fed_not_owner", lang))
        return
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer(t("subfed_usage", lang))
        return
    target = parts[1]
    if target == fed_id or await session.get(Federation, target) is None:
        await msg.answer(t("fed_not_found", lang))
        return
    cnt = await session.scalar(
        select(func.count()).select_from(FedSub).where(FedSub.fed_id == fed_id)
    )
    if (cnt or 0) >= MAX_SUBS:
        await msg.answer(t("subfed_max", lang, n=MAX_SUBS))
        return
    exists = (
        (
            await session.execute(
                select(FedSub).where(FedSub.fed_id == fed_id, FedSub.target_fed_id == target)
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(FedSub(fed_id=fed_id, target_fed_id=target))
        await session.commit()
    await msg.answer(t("subfed_done", lang))


@router.message(Command("unsubfed"))
async def cmd_unsubfed(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    fed_id = await get_chat_fed(session, msg.chat.id)
    if (
        fed_id is None
        or msg.from_user is None
        or await _owns_fed(session, fed_id, msg.from_user.id) is None
    ):
        await msg.answer(t("fed_not_owner", lang))
        return
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer(t("subfed_usage", lang))
        return
    await session.execute(
        delete(FedSub).where(FedSub.fed_id == fed_id, FedSub.target_fed_id == parts[1])
    )
    await session.commit()
    await msg.answer(t("unsubfed_done", lang))


@router.message(Command("fedsubs"))
async def cmd_fedsubs(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    rows = (
        (await session.execute(select(FedSub.target_fed_id).where(FedSub.fed_id == fed_id)))
        .scalars()
        .all()
    )
    if not rows:
        await msg.answer(t("fedsubs_empty", lang))
        return
    lines = [f"• <code>{r}</code>" for r in rows]
    await msg.answer(t("fedsubs_list", lang, items="\n".join(lines)))


# ── Fed admin + log ───────────────────────────────────────────────────────────


@router.message(Command("fedpromote"))
async def cmd_fedpromote(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    fed_id = await get_chat_fed(session, msg.chat.id)
    if (
        fed_id is None
        or msg.from_user is None
        or await _owns_fed(session, fed_id, msg.from_user.id) is None
    ):
        await msg.answer(t("fed_not_owner", lang))
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    exists = (
        (
            await session.execute(
                select(FedAdmin).where(FedAdmin.fed_id == fed_id, FedAdmin.user_id == uid)
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(FedAdmin(fed_id=fed_id, user_id=uid))
        await session.commit()
    await msg.answer(t("fedpromote_done", lang, user=_mention(uid, name)))


@router.message(Command("feddemote"))
async def cmd_feddemote(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    fed_id = await get_chat_fed(session, msg.chat.id)
    if (
        fed_id is None
        or msg.from_user is None
        or await _owns_fed(session, fed_id, msg.from_user.id) is None
    ):
        await msg.answer(t("fed_not_owner", lang))
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    await session.execute(
        delete(FedAdmin).where(FedAdmin.fed_id == fed_id, FedAdmin.user_id == uid)
    )
    await session.commit()
    await msg.answer(t("feddemote_done", lang, user=_mention(uid, name)))


@router.message(Command("fedstat"))
async def cmd_fedstat(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    fed_id = await get_chat_fed(session, msg.chat.id)
    if fed_id is None:
        await msg.answer(t("chatfed_none", lang))
        return
    fed = await session.get(Federation, fed_id)
    chats, bans, subs = await fed_stats(session, fed_id)
    await msg.answer(
        t(
            "fedinfo",
            lang,
            name=_esc(fed.name if fed else fed_id),
            fid=fed_id,
            owner=fed.owner_user_id if fed else 0,
            chats=chats,
            bans=bans,
            subs=subs,
        )
    )


@router.message(Command("setfedlog"))
async def cmd_setfedlog(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if not await _group_admin(msg, bot, lang):
        return
    fed_id = await get_chat_fed(session, msg.chat.id)
    if (
        fed_id is None
        or msg.from_user is None
        or await _owns_fed(session, fed_id, msg.from_user.id) is None
    ):
        await msg.answer(t("fed_not_owner", lang))
        return
    fed = await session.get(Federation, fed_id)
    if fed is not None:
        fed.log_chat_id = msg.chat.id
        await session.commit()
    await msg.answer(t("setfedlog_done", lang))


def _esc(s: str) -> str:
    import html

    return html.escape(s or "")
