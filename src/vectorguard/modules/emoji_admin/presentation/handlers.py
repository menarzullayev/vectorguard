"""ROOT admin — custom emoji tizimini bot+bazadan sozlash.

Faqat settings.root_admins. /emoji /emojiset /emojifind /emojipacks /emojireload.
"""

from __future__ import annotations

import html
import logging

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.shared.domain.emoji import DEFAULT_SLOTS, set_slot
from vectorguard.shared.infrastructure.db.models import EmojiPackItem, EmojiSlot
from vectorguard.shared.infrastructure.emoji import load_registry, sync_catalog

log = logging.getLogger(__name__)
router = Router(name="emoji_admin")


def _is_root(msg: Message) -> bool:
    return msg.from_user is not None and msg.from_user.id in settings.root_admins


def _preview(emoji_id: str, base: str) -> str:
    return f'<tg-emoji emoji-id="{html.escape(emoji_id)}">{html.escape(base or "❔")}</tg-emoji>'


@router.message(Command("emoji"))
async def cmd_emoji(msg: Message, session: AsyncSession) -> None:
    if not _is_root(msg):
        return
    rows = (await session.execute(select(EmojiSlot).order_by(EmojiSlot.slot))).scalars().all()
    if not rows:
        await msg.answer("Slotlar bo'sh (seed hali ishlamagan?).")
        return
    lines = ["🛡 <b>Emoji slotlari</b> (ROOT):"]
    for r in rows:
        lines.append(
            f"{_preview(r.emoji_id, r.fallback)} <code>{html.escape(r.slot)}</code> "
            f"— <code>{html.escape(r.emoji_id)}</code>"
        )
    lines.append("\nO'zgartirish: <code>/emojiset &lt;slot&gt; &lt;emoji_id&gt; [fallback]</code>")
    await msg.answer("\n".join(lines))


@router.message(Command("emojiset"))
async def cmd_emojiset(msg: Message, session: AsyncSession) -> None:
    if not _is_root(msg):
        return
    parts = (msg.text or "").split()
    if len(parts) < 3 or not parts[2].isdigit():
        await msg.answer("Foydalanish: /emojiset &lt;slot&gt; &lt;emoji_id&gt; [fallback]")
        return
    slot, emoji_id = parts[1][:32], parts[2][:24]
    fallback = parts[3][:16] if len(parts) > 3 else None
    row = await session.get(EmojiSlot, slot)
    if fallback is None:
        # fallback berilmasa: mavjud slot yoki katalog base yoki default
        if row is not None:
            fallback = row.fallback
        else:
            it = (
                await session.execute(
                    select(EmojiPackItem.base).where(EmojiPackItem.emoji_id == emoji_id).limit(1)
                )
            ).scalar()
            fallback = it or DEFAULT_SLOTS.get(slot, ("", "❔"))[1]
    if row is None:
        session.add(EmojiSlot(slot=slot, emoji_id=emoji_id, fallback=fallback))
    else:
        row.emoji_id, row.fallback = emoji_id, fallback
    await session.commit()
    set_slot(slot, emoji_id, fallback)  # registry darhol yangilanadi
    await msg.answer(
        f"{_preview(emoji_id, fallback)} <code>{html.escape(slot)}</code> "
        f"→ <code>{html.escape(emoji_id)}</code> o'rnatildi."
    )


@router.message(Command("emojifind"))
async def cmd_emojifind(msg: Message, session: AsyncSession) -> None:
    if not _is_root(msg):
        return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer("Foydalanish: /emojifind &lt;emoji&gt;  (masalan /emojifind ⭐)")
        return
    base = parts[1].strip()
    rows = (
        (await session.execute(select(EmojiPackItem).where(EmojiPackItem.base == base).limit(20)))
        .scalars()
        .all()
    )
    if not rows:
        await msg.answer(f"'{html.escape(base)}' bo'yicha katalogda topilmadi.")
        return
    lines = [f"🔎 <b>{html.escape(base)}</b> — {len(rows)} ta (max 20):"]
    for r in rows:
        lines.append(
            f"{_preview(r.emoji_id, r.base)} <code>{html.escape(r.emoji_id)}</code> "
            f"<i>[{html.escape(r.pack)}]</i>"
        )
    lines.append("\nTanlash: <code>/emojiset &lt;slot&gt; &lt;emoji_id&gt;</code>")
    await msg.answer("\n".join(lines))


@router.message(Command("emojipacks"))
async def cmd_emojipacks(msg: Message, session: AsyncSession) -> None:
    if not _is_root(msg):
        return
    rows = (
        await session.execute(select(EmojiPackItem.pack, func.count()).group_by(EmojiPackItem.pack))
    ).all()
    total = sum(c for _, c in rows)
    lines = [f"📦 <b>Emoji katalogi</b> — jami {total}:"]
    for pack, c in rows:
        lines.append(f"• <code>{html.escape(pack)}</code> — {c}")
    await msg.answer("\n".join(lines))


@router.message(Command("emojireload"))
async def cmd_emojireload(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if not _is_root(msg):
        return
    await load_registry(session)
    await msg.answer("♻️ Emoji registry qayta yuklandi.")


@router.message(Command("emojisync"))
async def cmd_emojisync(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Katalogni data/emoji_packs.json'dan yangilaydi (yangi packlar qo'shilganda)."""
    if not _is_root(msg):
        return
    added = await sync_catalog(session)
    await msg.answer(f"🔄 Katalog yangilandi — +{added} yangi emoji import qilindi.")
