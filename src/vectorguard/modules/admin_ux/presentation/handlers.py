"""W7 — Admin UX: approval, disable, import/export/reset, privacy, action topic."""

from __future__ import annotations

import contextlib
import html
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.enums import ButtonStyle
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichMessage,
    LinkPreviewOptions,
    Message,
    TelegramObject,
    WebAppInfo,
)
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.admin_ux.application.rose_import import is_rose_export, rose_to_import
from vectorguard.shared.domain.blocklist import ACTIONS as BL_ACTIONS
from vectorguard.shared.domain.blocklist import MODES as BL_MODES
from vectorguard.shared.domain.blocklist import TEXT_MODES
from vectorguard.shared.domain.emoji import icon as _emoji_icon
from vectorguard.shared.domain.locks import LOCK_ACTIONS, LOCK_TYPES
from vectorguard.shared.domain.tiers import effective_tier, limit_for
from vectorguard.shared.infrastructure.antiad_cache import antiad_cache
from vectorguard.shared.infrastructure.antiflood import admin_cache, flood_config
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.data_export import build_export
from vectorguard.shared.infrastructure.db.models import (
    AllowedChannel,
    ApprovedUser,
    BlacklistWord,
    DisabledCommand,
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
    Group,
    JoinRequest,
    KeywordFilter,
    Lock,
    Note,
    ReportAdmin,
    Warn,
)
from vectorguard.shared.infrastructure.filter_cache import filter_cache
from vectorguard.shared.infrastructure.lock_cache import lock_cache
from vectorguard.shared.infrastructure.moderation_helpers import (
    _ensure_group,
    _lang,
    _mention,
    _resolve,
)
from vectorguard.shared.infrastructure.user_lang import resolve_lang
from vectorguard.shared.presentation import privacy_content as pc
from vectorguard.shared.presentation.moderation_helpers import _guard

log = logging.getLogger(__name__)
router = Router(name="admin_ux")

_GROUP = ("group", "supergroup")

# O'chirib bo'ladigan buyruqlar (info/foydalanuvchi buyruqlari; boshqaruv buyruqlari EMAS).
DISABLEABLE = frozenset(
    {
        "stats",
        "rules",
        "report",
        "filters",
        "notes",
        "blocklist",
        "locks",
        "adminlist",
        "warns",
        "id",
        "fbanlist",
        "fedsubs",
        "chatfed",
        "fedstat",
        "fedinfo",
        "locktypes",
    }
)


# ── Disable middleware + cache ────────────────────────────────────────────────


class DisabledCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[frozenset[str], float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> frozenset[str]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        cmds = frozenset(
            c
            for (c,) in (
                await session.execute(
                    select(DisabledCommand.command).where(DisabledCommand.group_id == chat_id)
                )
            ).all()
        )
        self._cache[chat_id] = (cmds, now + self._ttl)
        return cmds

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


disabled_cache = DisabledCache()


def _extract_cmd(text: str) -> str | None:
    # aiogram Command parser boshidagi bo'shliqni tashlaydi → biz ham (bypass oldini).
    text = text.lstrip()
    if not text.startswith("/"):
        return None
    parts = text[1:].split(maxsplit=1)  # bo'sh ("/" yolg'iz) → [] → crash bo'lmasin
    if not parts:
        return None
    return parts[0].split("@", 1)[0].lower() or None


class DisableMiddleware(BaseMiddleware):
    """O'chirilgan buyruqni non-admin ishlatolmaydi (propagatsiya to'xtaydi)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        text = event.text or event.caption if isinstance(event, Message) else None
        if isinstance(event, Message) and event.chat.type in _GROUP and text:
            # caption-buyruqlar ham (aiogram Command message.text OR message.caption'ni o'qiydi)
            cmd = _extract_cmd(text)
            if cmd in DISABLEABLE:
                session = data.get("session")
                bot = data.get("bot")
                if session is not None and cmd in await disabled_cache.get(session, event.chat.id):
                    user = event.from_user
                    if user is not None and not await admin_cache.is_admin(
                        bot, event.chat.id, user.id
                    ):
                        return None  # o'chirilgan — handler'ga o'tkazmaymiz
        return await handler(event, data)


# ── W7-1 Approval ─────────────────────────────────────────────────────────────


@router.message(Command("approve"))
async def cmd_approve(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    exists = (
        (
            await session.execute(
                select(ApprovedUser).where(
                    ApprovedUser.group_id == msg.chat.id, ApprovedUser.user_id == uid
                )
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(ApprovedUser(group_id=msg.chat.id, user_id=uid))
        await session.commit()
    approved_cache.invalidate(msg.chat.id)
    await msg.answer(t("approve_done", lang, user=_mention(uid, name)))


@router.message(Command("unapprove"))
async def cmd_unapprove(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    await session.execute(
        delete(ApprovedUser).where(
            ApprovedUser.group_id == msg.chat.id, ApprovedUser.user_id == uid
        )
    )
    await session.commit()
    approved_cache.invalidate(msg.chat.id)
    await msg.answer(t("unapprove_done", lang, user=_mention(uid, name)))


@router.message(Command("approval"))
async def cmd_approval(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    ids = await approved_cache.get(session, msg.chat.id)
    key = "approval_yes" if uid in ids else "approval_no"
    await msg.answer(t(key, lang, user=_mention(uid, name)))


@router.message(Command("approved"))
async def cmd_approved(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    ids = await approved_cache.get(session, msg.chat.id)
    if not ids:
        await msg.answer(t("approved_empty", lang))
        return
    body = ", ".join(f"<code>{i}</code>" for i in sorted(ids))
    await msg.answer(t("approved_list", lang, items=body))


# ── W7-2 Disable / Enable ─────────────────────────────────────────────────────


@router.message(Command("disable"))
async def cmd_disable(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower().lstrip("/") not in DISABLEABLE:
        await msg.answer(t("disable_usage", lang, cmds=", ".join(sorted(DISABLEABLE))))
        return
    cmd = parts[1].lower().lstrip("/")
    exists = (
        (
            await session.execute(
                select(DisabledCommand).where(
                    DisabledCommand.group_id == msg.chat.id, DisabledCommand.command == cmd
                )
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(DisabledCommand(group_id=msg.chat.id, command=cmd))
        await session.commit()
    disabled_cache.invalidate(msg.chat.id)
    await msg.answer(t("disable_done", lang, cmd=cmd))


@router.message(Command("enable"))
async def cmd_enable(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer(t("disable_usage", lang, cmds=", ".join(sorted(DISABLEABLE))))
        return
    cmd = parts[1].lower().lstrip("/")
    await session.execute(
        delete(DisabledCommand).where(
            DisabledCommand.group_id == msg.chat.id, DisabledCommand.command == cmd
        )
    )
    await session.commit()
    disabled_cache.invalidate(msg.chat.id)
    await msg.answer(t("enable_done", lang, cmd=cmd))


@router.message(Command("disabled"))
async def cmd_disabled(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    cmds = await disabled_cache.get(session, msg.chat.id)
    if not cmds:
        await msg.answer(t("disabled_empty", lang))
        return
    await msg.answer(t("disabled_list", lang, items=", ".join(sorted(cmds))))


@router.message(Command("disableable"))
async def cmd_disableable(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    await msg.answer(t("disableable_list", lang, items=", ".join(sorted(DISABLEABLE))))


# ── W7-3 Action topic ─────────────────────────────────────────────────────────


@router.message(Command("actiontopic"))
async def cmd_actiontopic(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    grp = await _ensure_group(session, msg)
    grp.action_topic_id = msg.message_thread_id  # None = umumiy
    await session.commit()
    await msg.answer(t("actiontopic_set", lang, tid=msg.message_thread_id or 0))


# ── W7-4 Export / Import / Reset ──────────────────────────────────────────────


async def _build_export(session: AsyncSession, group: Group) -> dict[str, Any]:
    locks = [
        {"type": r.lock_type, "action": r.action, "reason": r.reason}
        for r in (await session.execute(select(Lock).where(Lock.group_id == group.id)))
        .scalars()
        .all()
    ]
    blocklist = [
        {"word": r.word, "mode": r.match_mode, "action": r.action, "reason": r.reason}
        for r in (
            await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == group.id))
        )
        .scalars()
        .all()
    ]
    filters = [
        {"keyword": r.keyword, "reply": r.reply, "mode": r.match_mode}
        for r in (
            await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == group.id))
        )
        .scalars()
        .all()
    ]
    notes = [
        {"trigger": r.trigger, "content": r.content}
        for r in (await session.execute(select(Note).where(Note.group_id == group.id)))
        .scalars()
        .all()
    ]
    approved = [
        r.user_id
        for r in (
            await session.execute(select(ApprovedUser).where(ApprovedUser.group_id == group.id))
        )
        .scalars()
        .all()
    ]
    allowed = [
        {"chat_id": r.chat_id, "title": r.title}
        for r in (
            await session.execute(select(AllowedChannel).where(AllowedChannel.group_id == group.id))
        )
        .scalars()
        .all()
    ]
    disabled = [
        r.command
        for r in (
            await session.execute(
                select(DisabledCommand).where(DisabledCommand.group_id == group.id)
            )
        )
        .scalars()
        .all()
    ]
    reports = [
        r.user_id
        for r in (
            await session.execute(select(ReportAdmin).where(ReportAdmin.group_id == group.id))
        )
        .scalars()
        .all()
    ]
    return {
        "version": 2,
        "group": {
            # greetings / rules
            "welcome_message": group.welcome_message,
            "welcome_media_id": group.welcome_media_id,
            "welcome_media_type": group.welcome_media_type,
            "rules_text": group.rules_text,
            "goodbye_text": group.goodbye_text,
            "clean_welcome": group.clean_welcome,
            "welcome_enabled": group.welcome_enabled,
            "goodbye_enabled": group.goodbye_enabled,
            # moderation
            "clean_service": group.clean_service,
            "filter_links": group.filter_links,
            "clean_commands": group.clean_commands,
            "clean_service_mask": group.clean_service_mask,
            "clean_command_mask": group.clean_command_mask,
            "antichannelpin": group.antichannelpin,
            "cleanlinked": group.cleanlinked,
            "admin_error": group.admin_error,
            "anon_admin": group.anon_admin,
            "warn_limit": group.warn_limit,
            "warn_action": group.warn_action,
            "warn_time_min": group.warn_time_min,
            "lock_action": group.lock_action,
            "blocklist_action": group.blocklist_action,
            # captcha / join
            "captcha_mode": group.captcha_mode,
            "open_captcha": group.open_captcha,
            "verify_timeout_min": group.verify_timeout_min,
            # antiflood / antiraid
            "flood_max": group.flood_max,
            "flood_window": group.flood_window,
            "flood_mute": group.flood_mute,
            "flood_action": group.flood_action,
            "antiraid_auto": group.antiraid_auto,
            # anti-ad
            "antiad_enabled": group.antiad_enabled,
            "antiad_action": group.antiad_action,
            "antiad_threshold": group.antiad_threshold,
            "antiad_grace_sec": group.antiad_grace_sec,
            # misc
            "verified_tag": group.verified_tag,
            "language": group.language,
        },
        "locks": locks,
        "blocklist": blocklist,
        "filters": filters,
        "notes": notes,
        "approved_users": approved,
        "allowed_channels": allowed,
        "disabled_commands": disabled,
        "report_admins": reports,
    }


@router.message(Command("export"))
async def cmd_export(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    data = await _build_export(session, group)
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    doc = BufferedInputFile(payload, filename="vectorguard_export.json")
    await msg.answer_document(doc, caption=t("export_done", lang))


# Import maydonlari. tier/monetizatsiya/identifikatsiya/internal maydonlar ATAYLAB tashqarida
# (import monetizatsiya yoki identifikatsiyani buzmasin). String uzunliklari DB ustun
# cheklovlariga mos — PG/MySQL overflow bermasin (SQLite jim qabul qilib xatoni yashirardi).
_STR_FIELDS: dict[str, int] = {
    "welcome_message": 1000,
    "welcome_media_id": 255,
    "welcome_media_type": 16,
    "rules_text": 2000,
    "goodbye_text": 1000,
    "warn_action": 16,
    "lock_action": 16,
    "blocklist_action": 16,
    "captcha_mode": 12,
    "flood_action": 16,
    "antiad_action": 16,
    "verified_tag": 16,
    "language": 5,
}
_INT_FIELDS = (
    "warn_limit",
    "warn_time_min",
    "flood_max",
    "flood_window",
    "flood_mute",
    "antiad_threshold",
    "antiad_grace_sec",
    "verify_timeout_min",
    "clean_service_mask",
    "clean_command_mask",
)
_BOOL_FIELDS = (
    "clean_service",
    "filter_links",
    "clean_welcome",
    "admin_error",
    "anon_admin",
    "clean_commands",
    "antiraid_auto",
    "antiad_enabled",
    "open_captcha",
    "antichannelpin",
    "cleanlinked",
    "welcome_enabled",
    "goodbye_enabled",
)
# Tarif limiti yo'q child jadvallar (approved/allowed/disabled/report) uchun qat'iy chegara.
_MISC_IMPORT_CAP = 1000


def _apply_group_fields(group: Group, gd: dict[str, Any]) -> None:
    """Import qiymatlarini TUR + uzunlik bilan qo'llaymiz (buzuq/qo'lda JSON zarar qilmasin)."""
    for f, maxlen in _STR_FIELDS.items():
        if f in gd:
            v = gd[f]
            setattr(group, f, str(v)[:maxlen] if v is not None else None)
    for f in _INT_FIELDS:
        if f in gd and isinstance(gd[f], int) and not isinstance(gd[f], bool):
            setattr(group, f, gd[f])
    for f in _BOOL_FIELDS:
        if f in gd:
            setattr(group, f, bool(gd[f]))


async def _apply_import(session: AsyncSession, group: Group, data: dict[str, Any]) -> None:
    gid = group.id
    tier = effective_tier(group)  # import ham tarif limitiga bo'ysunadi (monetizatsiya bypass yo'q)
    if isinstance(data.get("group"), dict):
        _apply_group_fields(group, data["group"])
    # Kolleksiyani FAQAT kalit mavjud bo'lsa almashtiramiz (qisman JSON data yo'qotmasin).
    # Qiymatlar VALIDATSIYA + dedupe + TARIF limiti bilan cheklanadi.
    if isinstance(data.get("locks"), list):
        await session.execute(delete(Lock).where(Lock.group_id == gid))
        cap = limit_for(tier, "locks")
        lseen: set[str] = set()
        for item in data["locks"]:
            if len(lseen) >= cap:
                break
            if isinstance(item, str):  # v1 orqaga-moslik: oddiy tur satri
                lt, l_action, l_reason = item, None, None
            elif isinstance(item, dict) and isinstance(item.get("type"), str):
                lt = item["type"]
                la = item.get("action")
                l_action = la if la in LOCK_ACTIONS else None
                l_reason = str(item["reason"])[:200] if item.get("reason") else None
            else:
                continue
            lt = lt.lower()
            if lt not in LOCK_TYPES or lt in lseen:
                continue
            lseen.add(lt)
            session.add(Lock(group_id=gid, lock_type=lt, action=l_action, reason=l_reason))
    if isinstance(data.get("blocklist"), list):
        await session.execute(delete(BlacklistWord).where(BlacklistWord.group_id == gid))
        cap = limit_for(tier, "blocklist")
        seen: set[str] = set()
        for b in data["blocklist"]:
            if len(seen) >= cap:
                break
            if not (isinstance(b, dict) and b.get("word")):
                continue
            word = str(b["word"]).lower()[:128]
            if word in seen:
                continue
            seen.add(word)
            mode = str(b.get("mode", "word"))
            action = b.get("action")
            session.add(
                BlacklistWord(
                    group_id=gid,
                    word=word,
                    match_mode=mode if mode in BL_MODES else "word",
                    action=action if action in BL_ACTIONS else None,
                    reason=(str(b["reason"])[:200] if b.get("reason") else None),
                )
            )
    if isinstance(data.get("filters"), list):
        await session.execute(delete(KeywordFilter).where(KeywordFilter.group_id == gid))
        cap = limit_for(tier, "filters")
        fseen: set[str] = set()
        for f in data["filters"]:
            if len(fseen) >= cap:
                break
            if not (isinstance(f, dict) and f.get("keyword") and f.get("reply")):
                continue
            kw = str(f["keyword"]).lower()[:128]
            if kw in fseen:
                continue
            fseen.add(kw)
            mode = str(f.get("mode", "word"))
            session.add(
                KeywordFilter(
                    group_id=gid,
                    keyword=kw,
                    reply=str(f["reply"])[:2000],
                    match_mode=mode if mode in TEXT_MODES else "word",
                )
            )
    if isinstance(data.get("notes"), list):
        await session.execute(delete(Note).where(Note.group_id == gid))
        cap = limit_for(tier, "notes")
        nseen: set[str] = set()
        for n in data["notes"]:
            if len(nseen) >= cap:
                break
            if not (isinstance(n, dict) and n.get("trigger") and n.get("content")):
                continue
            tr = str(n["trigger"]).lower()[:64]
            if tr in nseen:
                continue
            nseen.add(tr)
            session.add(Note(group_id=gid, trigger=tr, content=str(n["content"])[:2000]))
    if isinstance(data.get("approved_users"), list):
        await session.execute(delete(ApprovedUser).where(ApprovedUser.group_id == gid))
        aseen: set[int] = set()
        for au in data["approved_users"]:
            if len(aseen) >= _MISC_IMPORT_CAP:
                break
            if isinstance(au, int) and not isinstance(au, bool) and au not in aseen:
                aseen.add(au)
                session.add(ApprovedUser(group_id=gid, user_id=au))
    if isinstance(data.get("allowed_channels"), list):
        await session.execute(delete(AllowedChannel).where(AllowedChannel.group_id == gid))
        cseen: set[int] = set()
        for ch in data["allowed_channels"]:
            if len(cseen) >= _MISC_IMPORT_CAP:
                break
            if not (isinstance(ch, dict) and isinstance(ch.get("chat_id"), int)):
                continue
            cid = ch["chat_id"]
            if isinstance(cid, bool) or cid in cseen:
                continue
            cseen.add(cid)
            ctitle = ch.get("title")
            session.add(
                AllowedChannel(
                    group_id=gid, chat_id=cid, title=(str(ctitle)[:255] if ctitle else None)
                )
            )
    if isinstance(data.get("disabled_commands"), list):
        await session.execute(delete(DisabledCommand).where(DisabledCommand.group_id == gid))
        dseen: set[str] = set()
        for cmd in data["disabled_commands"]:
            if len(dseen) >= _MISC_IMPORT_CAP:
                break
            if not isinstance(cmd, str):
                continue
            cmd2 = cmd.lower()[:32]
            if not cmd2 or cmd2 in dseen:
                continue
            dseen.add(cmd2)
            session.add(DisabledCommand(group_id=gid, command=cmd2))
    if isinstance(data.get("report_admins"), list):
        await session.execute(delete(ReportAdmin).where(ReportAdmin.group_id == gid))
        rseen: set[int] = set()
        for ru in data["report_admins"]:
            if len(rseen) >= _MISC_IMPORT_CAP:
                break
            if isinstance(ru, int) and not isinstance(ru, bool) and ru not in rseen:
                rseen.add(ru)
                session.add(ReportAdmin(group_id=gid, user_id=ru))
    await session.commit()


@router.message(Command("import"))
async def cmd_import(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    reply = msg.reply_to_message
    if reply is None or (reply.document is None and not reply.text):
        await msg.answer(t("import_usage", lang))
        return
    try:
        if reply.document is not None:
            file = await bot.get_file(reply.document.file_id)
            # reason: download_file returns a wider file type
            buf = await bot.download_file(file.file_path)  # type: ignore[arg-type]
            raw = buf.read().decode("utf-8") if buf is not None else "{}"
        else:
            raw = reply.text or "{}"
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except Exception:
        await msg.answer(t("import_bad", lang))
        return
    if is_rose_export(data):  # @MissRose_bot /export faylini avto-aniqlab o'giramiz
        data = rose_to_import(data)
    group = await _ensure_group(session, msg)
    try:
        await _apply_import(session, group, data)
    except Exception:
        await session.rollback()
        log.warning("import failed chat=%s", msg.chat.id)
        await msg.answer(t("import_bad", lang))
        return
    # Import qilingan har bir sozlama guruhidagi keshni yangilaymiz (darhol kuchga kirsin).
    filter_cache.invalidate(msg.chat.id)
    lock_cache.invalidate(msg.chat.id)
    approved_cache.invalidate(msg.chat.id)
    disabled_cache.invalidate(msg.chat.id)
    flood_config.invalidate(msg.chat.id)
    antiad_cache.invalidate(msg.chat.id)
    await msg.answer(t("import_done", lang))


@router.message(Command("reset"))
async def cmd_reset(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    gid = msg.chat.id
    for tbl in (Lock, BlacklistWord, KeywordFilter, Note, ApprovedUser, DisabledCommand):
        await session.execute(delete(tbl).where(tbl.group_id == gid))
    group = await session.get(Group, gid)
    if group is not None:
        group.welcome_message = group.rules_text = group.goodbye_text = None
        group.clean_service = group.filter_links = group.clean_welcome = False
        group.lock_action = group.blocklist_action = group.captcha_mode = None
    await session.commit()
    for cache in (filter_cache, lock_cache, approved_cache, disabled_cache):
        cache.invalidate(gid)
    await msg.answer(t("reset_done", lang))


# ── Maxfiylik markazi (bizning uslub — Rose'ning 5 ketma-ket tugmasidan farqli) ─


def _privacy_menu_kb(lang: str) -> InlineKeyboardMarkup:
    """Maxfiylik markazi menyusi — kompakt, harakatga yo'naltirilgan (Rose'dan farqli)."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=pc.ui(lang, "btn_policy"),
                callback_data="pv:full",
                style=ButtonStyle.PRIMARY,  # 🔵 asosiy
                icon_custom_emoji_id=_emoji_icon("book"),
            )
        ],
        [
            InlineKeyboardButton(
                text=pc.ui(lang, "btn_collect"),
                callback_data="pv:collect",
                style=ButtonStyle.SUCCESS,  # 🟢
                icon_custom_emoji_id=_emoji_icon("stats"),
            ),
            InlineKeyboardButton(
                text=pc.ui(lang, "btn_rights"),
                callback_data="pv:rights",
                style=ButtonStyle.SUCCESS,  # 🟢
                icon_custom_emoji_id=_emoji_icon("check"),
            ),
        ],
        [
            InlineKeyboardButton(
                text=pc.ui(lang, "btn_getdata"),
                callback_data="pv:getdata",
                style=ButtonStyle.SUCCESS,  # 🟢 eksport (ijobiy)
                icon_custom_emoji_id=_emoji_icon("chartup"),
            ),
            InlineKeyboardButton(
                text=pc.ui(lang, "btn_delete"),
                callback_data="pv:delete",
                style=ButtonStyle.DANGER,  # 🔴 buzg'unchi (o'chirish)
                icon_custom_emoji_id=_emoji_icon("cross"),
            ),
        ],
    ]
    if settings.webhook_base_url:
        url = settings.webhook_base_url.rstrip("/") + "/webapp/privacy.html"
        rows.append(
            [
                InlineKeyboardButton(
                    text=pc.ui(lang, "webapp_open"),
                    web_app=WebAppInfo(url=url),
                    style=ButtonStyle.PRIMARY,  # 🔵
                    icon_custom_emoji_id=_emoji_icon("shield"),
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _privacy_menu_text(lang: str) -> str:
    from vectorguard.shared.domain.emoji import ce

    return f"{ce('shield')} <b>{pc.ui(lang, 'menu_title')}</b>\n\n{pc.section(lang, 'intro')}"


async def _send_policy(target: Message, bot: Bot, lang: str) -> None:
    """To'liq siyosat — BITTA boy xabar. 3 bosqichli fallback:

    1) native rich xabar (Bot API 10.1 sendRichMessage) — yagona post, >4096, ichida
       sarlavha/ro'yxat/blockquote (hech qayerga bosmasdan chatda o'qiladi);
    2) Telegraph Instant View link-post;
    3) bo'laklarga bo'lingan matn.
    """
    from vectorguard.shared.domain.emoji import ce

    # 1) native rich message
    try:
        await bot.send_rich_message(
            chat_id=target.chat.id,
            rich_message=InputRichMessage(html=pc.full_html(lang)),
        )
        return
    except TelegramAPIError:
        log.warning("send_rich_message failed, falling back to telegraph/chunks")

    # 2) Telegraph Instant View
    url = pc.telegraph_url(lang)
    if url:
        text = (
            f"{ce('shield')} <b>{pc.ui(lang, 'menu_title')}</b>\n\n"
            f"{pc.section(lang, 'intro')}\n\n"
            f'<a href="{html.escape(url, quote=True)}">{pc.ui(lang, "webapp_open")}</a>'
        )
        await target.answer(
            text,
            link_preview_options=LinkPreviewOptions(
                url=url, show_above_text=True, prefer_large_media=True
            ),
        )
        return

    # 3) chunked matn
    for chunk in pc.full_document(lang):
        await target.answer(chunk)


async def _send_section(target: Message, bot: Bot, lang: str, key: str) -> None:
    """Bitta bo'limni native rich xabar sifatida yuboradi (fallback: oddiy xabar)."""
    try:
        await bot.send_rich_message(
            chat_id=target.chat.id,
            rich_message=InputRichMessage(html=pc.section_html(lang, key)),
        )
    except TelegramAPIError:
        await target.answer(pc.section_message(lang, key))


async def _send_getdata(
    target: Message, bot: Bot, user_id: int, raw_name: str, lang: str, session: AsyncSession
) -> None:
    """GDPR eksporti — native rich xulosa + JSON hujjat (Rose'dan kuchliroq).

    'tayyorlanmoqda' matn o'rniga upload_document STATUS (chatda ortiqcha xabar yo'q).
    """
    name = html.escape(raw_name or str(user_id))
    with contextlib.suppress(TelegramAPIError):
        await bot.send_chat_action(target.chat.id, "upload_document")
    data, summary_plain, summary_html = await build_export(session, user_id, name=name, lang=lang)
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    doc = BufferedInputFile(payload, filename=f"vectorguard_data_{user_id}.json")
    # native rich xulosa (fallback: oddiy matn)
    try:
        await bot.send_rich_message(
            chat_id=target.chat.id, rich_message=InputRichMessage(html=summary_html)
        )
    except TelegramAPIError:
        await target.answer(summary_plain)
    await target.answer_document(doc, caption=pc.ui(lang, "getdata_caption").format(name=name))


@router.message(Command("privacy"))
async def cmd_privacy(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    uid = msg.from_user.id
    if msg.chat.type in _GROUP:
        warns = await session.scalar(
            select(func.count())
            .select_from(Warn)
            .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
        )
        from vectorguard.shared.domain.emoji import ce

        approved = uid in await approved_cache.get(session, msg.chat.id)
        await msg.answer(
            t(
                "privacy_group",
                lang,
                warns=warns or 0,
                approved=(ce("check") if approved else ce("cross")),
            )
        )
    else:
        await msg.answer(_privacy_menu_text(lang), reply_markup=_privacy_menu_kb(lang))


@router.message(Command("policy"))
async def cmd_policy(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """To'liq maxfiylik siyosati — yagona native rich xabar (Bot API 10.1)."""
    lang = await _lang(msg, session)
    await _send_policy(msg, bot, lang)


@router.message(Command("policybuild"))
async def cmd_policybuild(msg: Message, session: AsyncSession) -> None:
    """ROOT: Telegraph siyosat sahifalarini (uz/ru/en) qayta yaratadi/yangilaydi."""
    if msg.from_user is None or msg.from_user.id not in settings.root_admins:
        return

    from vectorguard.shared.presentation import telegraph

    data_file = pc.DATA_DIR / "policy_telegraph.json"
    existing = None
    try:
        existing = json.loads(data_file.read_text(encoding="utf-8")).get("pages")
    except Exception:
        existing = None
    await msg.answer("⏳ Telegraph sahifalari yangilanmoqda...")
    try:
        result = await telegraph.publish_pages(settings.telegraph_token or None, existing)
    except Exception as e:
        log.exception("policybuild failed")
        await msg.answer(f"❌ Telegraph xatosi: {html.escape(str(e))}")
        return
    data_file.write_text(
        json.dumps({"pages": result["pages"]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    pc.reload_content()
    lines = ["✅ Siyosat sahifalari yangilandi:"]
    for lang, pg in result["pages"].items():
        lines.append(f"• <b>{lang}</b>: {html.escape(pg['url'])}")
    if result["access_token"] != settings.telegraph_token:
        lines.append(
            "\n⚠️ Yangi token yaratildi — .env'ga saqlang:\n"
            f"<code>TELEGRAPH_TOKEN={html.escape(result['access_token'])}</code>"
        )
    await msg.answer("\n".join(lines), link_preview_options=LinkPreviewOptions(is_disabled=True))


@router.message(Command("getdata"))
async def cmd_getdata(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """GDPR ma'lumot eksporti (JSON + rich xulosa). Faqat DM — leak oldini."""
    if msg.from_user is None:
        return
    lang = await _lang(msg, session)
    if msg.chat.type in _GROUP:
        await msg.answer(t("getdata_dm_only", lang))
        return
    await _send_getdata(msg, bot, msg.from_user.id, msg.from_user.full_name, lang, session)


@router.callback_query(F.data == "pv:full")
async def cb_pv_full(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await _send_policy(query.message, bot, lang)
    await query.answer()


@router.callback_query(F.data == "pv:collect")
async def cb_pv_collect(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await _send_section(query.message, bot, lang, "collect")
    await query.answer()


@router.callback_query(F.data == "pv:rights")
async def cb_pv_rights(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await _send_section(query.message, bot, lang, "rights")
    await query.answer()


@router.callback_query(F.data == "pv:getdata")
async def cb_pv_getdata(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if query.from_user is None or not isinstance(query.message, Message):
        await query.answer()
        return
    # DM-only — guruhda bosilsa shaxsiy ma'lumot to'kilmasin (leak oldini)
    if query.message.chat.type in _GROUP:
        await query.answer(t("privacy_dm_only_alert", lang), show_alert=True)
        return
    await _send_getdata(
        query.message, bot, query.from_user.id, query.from_user.full_name, lang, session
    )
    await query.answer()


@router.callback_query(F.data == "pv:delete")
async def cb_pv_delete(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.answer(t("forgetme_confirm", lang), reply_markup=_confirm_kb(lang))
    await query.answer()


# ── /forgetme — to'liq ma'lumot o'chirish (Rose kabi, tasdiq bilan) ──────────


def _confirm_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_forgetme_yes", lang),
                    callback_data="fm:yes",
                    style=ButtonStyle.DANGER,  # 🔴 buzg'unchi tasdiq
                    icon_custom_emoji_id=_emoji_icon("trash"),  # 🗑
                )
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_forgetme_no", lang),
                    callback_data="fm:no",
                    style=ButtonStyle.PRIMARY,  # 🔵 xavfsiz tanlov (bekor)
                    icon_custom_emoji_id=_emoji_icon("cancel"),  # 🚫
                )
            ],
        ]
    )


async def _delete_user_data(session: AsyncSession, uid: int) -> tuple[int, int, int]:
    """Foydalanuvchining shaxsiy ma'lumotini o'chiradi (warn/modlog QOLADI)."""
    ap = (
        await session.scalar(
            select(func.count()).select_from(ApprovedUser).where(ApprovedUser.user_id == uid)
        )
        or 0
    )
    fb = (
        await session.scalar(
            select(func.count()).select_from(FedBan).where(FedBan.banned_by == uid)
        )
        or 0
    )
    owned = (
        (await session.execute(select(Federation.id).where(Federation.owner_user_id == uid)))
        .scalars()
        .all()
    )
    # 1. approval'lar (barcha guruh) + join-request tarixi
    await session.execute(delete(ApprovedUser).where(ApprovedUser.user_id == uid))
    await session.execute(delete(JoinRequest).where(JoinRequest.user_id == uid))
    # 2. egasi bo'lgan federatsiyalar — to'liq cascade
    for fid in owned:
        for tbl in (FedChat, FedAdmin, FedBan):
            await session.execute(delete(tbl).where(tbl.fed_id == fid))
        await session.execute(
            delete(FedSub).where((FedSub.fed_id == fid) | (FedSub.target_fed_id == fid))
        )
        await session.execute(delete(Federation).where(Federation.id == fid))
    # 3. boshqa fedlardagi admin rollari + o'zi bergan fedban'lar
    await session.execute(delete(FedAdmin).where(FedAdmin.user_id == uid))
    await session.execute(delete(FedBan).where(FedBan.banned_by == uid))
    await session.commit()
    return ap, len(owned), fb


@router.message(Command("forgetme"))
async def cmd_forgetme(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.from_user is None:
        return
    await msg.answer(t("forgetme_confirm", lang), reply_markup=_confirm_kb(lang))


@router.callback_query(F.data == "start:privacy")
async def cb_start_privacy(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if query.from_user is None or not isinstance(query.message, Message):
        await query.answer()
        return
    # Maxfiylik markazi (export/delete tugmalari) faqat DM — guruhda ochilmasin
    if query.message.chat.type in _GROUP:
        await query.answer(t("privacy_dm_only_alert", lang), show_alert=True)
        return
    await query.message.answer(_privacy_menu_text(lang), reply_markup=_privacy_menu_kb(lang))
    await query.answer()


@router.callback_query(F.data == "fm:ask")
async def cb_fm_ask(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.answer(t("forgetme_confirm", lang), reply_markup=_confirm_kb(lang))
    await query.answer()


@router.callback_query(F.data == "fm:no")
async def cb_fm_no(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.edit_text(t("forgetme_cancel", lang))
    await query.answer()


@router.callback_query(F.data == "fm:yes")
async def cb_fm_yes(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if query.from_user is None:
        await query.answer()
        return
    ap, fed, fb = await _delete_user_data(session, query.from_user.id)
    if isinstance(query.message, Message):
        await query.message.edit_text(t("forgetme_done", lang, ap=ap, fed=fed, fb=fb))
    await query.answer()
