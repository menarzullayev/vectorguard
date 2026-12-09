"""Characterization of the federation handler (modules/federation/presentation): fed commands.

Pins the reply key, the database rows and the Telegram ban/unban calls each command makes today.
Written before PR2c moves the handler; a change here changes fed behaviour for group owners.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.federation.presentation import handlers as fh
from vectorguard.shared.infrastructure.db.models import (
    FedAdmin,
    FedBan,
    FedChat,
    Federation,
    FedSub,
)

OWNER = 9001
ADMIN = 9002
TARGET = 9003
CHAT = -1003001
CHAT2 = -1003002
FED = "f" * 32
OTHER_FED = "e" * 32


def _chat(chat_type: str = "supergroup", chat_id: int = CHAT) -> SimpleNamespace:
    return SimpleNamespace(id=chat_id, type=chat_type, title="Fed group")


def _msg(
    text: str,
    *,
    uid: int = OWNER,
    chat_type: str = "supergroup",
    chat_id: int = CHAT,
    reply_to: Any = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        chat=_chat(chat_type, chat_id),
        from_user=SimpleNamespace(id=uid, language_code="en", full_name="Owner"),
        text=text,
        reply_to_message=reply_to,
        message_id=5,
        message_thread_id=None,
        answer=AsyncMock(),
    )


def _bot(admin_ids: tuple[int, ...] = (OWNER, ADMIN)) -> AsyncMock:
    bot = AsyncMock()
    bot.id = 111222333

    async def get_chat_member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id in admin_ids else "member"
        return SimpleNamespace(status=status)

    bot.get_chat_member = AsyncMock(side_effect=get_chat_member)
    return bot


@pytest.fixture
def bans(monkeypatch: pytest.MonkeyPatch) -> dict[str, AsyncMock]:
    ban = AsyncMock(return_value=True)
    unban = AsyncMock(return_value=True)
    monkeypatch.setattr(fh, "ban_member", ban)
    monkeypatch.setattr(fh, "unban_member", unban)
    return {"ban": ban, "unban": unban}


async def _seed(session: AsyncSession) -> None:
    session.add_all(
        [
            Federation(id=FED, name="Main", owner_user_id=OWNER),
            Federation(id=OTHER_FED, name="Other", owner_user_id=TARGET),
            FedChat(chat_id=CHAT, fed_id=FED),
            FedChat(chat_id=CHAT2, fed_id=FED),
            FedAdmin(fed_id=FED, user_id=ADMIN),
        ]
    )
    await session.commit()


# ── fed lifecycle ───────────────────────────────────────────────────────────────
async def test_renamefed_usage_and_owner_only(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/renamefed")
    await fh.cmd_renamefed(m, session)
    m.answer.assert_awaited_once_with(t("renamefed_usage", "en"))

    other = _msg(f"/renamefed {OTHER_FED} Hijack", uid=OWNER)
    await fh.cmd_renamefed(other, session)
    other.answer.assert_awaited_once_with(t("fed_not_owner", "en"))
    assert (await session.get(Federation, OTHER_FED)).name == "Other"


async def test_renamefed_by_owner_truncates_to_128(session: AsyncSession) -> None:
    await _seed(session)
    name = "N" * 200
    m = _msg(f"/renamefed {FED} {name}")
    await fh.cmd_renamefed(m, session)
    fed = await session.get(Federation, FED)
    assert fed.name == "N" * 128
    m.answer.assert_awaited_once_with(t("renamefed_done", "en", name="N" * 128))


async def test_delfed_removes_fed_children_and_subscriptions(
    session: AsyncSession, bans: dict[str, AsyncMock]
) -> None:
    await _seed(session)
    session.add_all(
        [
            FedBan(fed_id=FED, user_id=TARGET, banned_by=OWNER),
            FedSub(fed_id=FED, target_fed_id=OTHER_FED),
            FedSub(fed_id=OTHER_FED, target_fed_id=FED),
        ]
    )
    await session.commit()
    m = _msg(f"/delfed {FED}")
    await fh.cmd_delfed(m, session)
    m.answer.assert_awaited_once_with(t("delfed_done", "en"))
    assert await session.get(Federation, FED) is None
    for model in (FedChat, FedAdmin, FedBan):
        rows = (await session.execute(select(model).where(model.fed_id == FED))).all()
        assert rows == []
    subs = (await session.execute(select(FedSub))).scalars().all()
    assert subs == []
    assert await session.get(Federation, OTHER_FED) is not None


async def test_delfed_non_owner_and_missing_id(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/delfed {FED}", uid=ADMIN)
    await fh.cmd_delfed(m, session)
    m.answer.assert_awaited_once_with(t("fed_not_owner", "en"))
    assert await session.get(Federation, FED) is not None

    m2 = _msg("/delfed")
    await fh.cmd_delfed(m2, session)
    m2.answer.assert_awaited_once_with(t("fed_id_usage", "en"))


async def test_myfeds_lists_owned_or_empty(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/myfeds")
    await fh.cmd_myfeds(m, session)
    text = m.answer.await_args.args[0]
    assert text == t("myfeds_list", "en", items=f"• <b>Main</b> — <code>{FED}</code>")

    empty = _msg("/myfeds", uid=12345)
    await fh.cmd_myfeds(empty, session)
    empty.answer.assert_awaited_once_with(t("myfeds_empty", "en"))


async def test_fedinfo_uses_argument_or_chat_fed(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/fedinfo {FED}", chat_type="private")
    await fh.cmd_fedinfo(m, session)
    expected = t("fedinfo", "en", name="Main", fid=FED, owner=OWNER, chats=2, bans=0, subs=0)
    m.answer.assert_awaited_once_with(expected)

    by_chat = _msg("/fedinfo")
    await fh.cmd_fedinfo(by_chat, session)
    assert by_chat.answer.await_args.args[0] == expected

    nowhere = _msg("/fedinfo", chat_type="private", chat_id=-100999)
    await fh.cmd_fedinfo(nowhere, session)
    nowhere.answer.assert_awaited_once_with(t("fed_id_usage", "en"))


async def test_fedinfo_unknown_fed_id(session: AsyncSession) -> None:
    m = _msg("/fedinfo nosuchfed", chat_type="private")
    await fh.cmd_fedinfo(m, session)
    m.answer.assert_awaited_once_with(t("fed_not_found", "en"))


# ── chat ↔ fed ──────────────────────────────────────────────────────────────────
async def test_joinfed_requires_group_admin(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/joinfed {FED}", chat_type="private")
    await fh.cmd_joinfed(m, _bot(), session)
    m.answer.assert_awaited_once_with(t("only_group", "en"))

    plain = _msg(f"/joinfed {FED}", uid=TARGET)
    await fh.cmd_joinfed(plain, _bot(), session)
    plain.answer.assert_awaited_once_with(t("only_admin", "en"))


async def test_joinfed_moves_existing_chat_to_new_fed(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/joinfed {OTHER_FED}", chat_id=CHAT)
    await fh.cmd_joinfed(m, _bot(), session)
    row = await session.get(FedChat, CHAT)
    assert row.fed_id == OTHER_FED
    m.answer.assert_awaited_once_with(t("joinfed_done", "en", name="Other"))


async def test_joinfed_usage_and_unknown(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/joinfed", chat_id=CHAT2)
    await fh.cmd_joinfed(m, _bot(), session)
    m.answer.assert_awaited_once_with(t("fed_id_usage", "en"))
    m2 = _msg("/joinfed ghost", chat_id=CHAT2)
    await fh.cmd_joinfed(m2, _bot(), session)
    m2.answer.assert_awaited_once_with(t("fed_not_found", "en"))


async def test_leavefed_removes_link_and_is_idempotent(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/leavefed", chat_id=CHAT2)
    await fh.cmd_leavefed(m, _bot(), session)
    assert await session.get(FedChat, CHAT2) is None
    m.answer.assert_awaited_once_with(t("leavefed_done", "en"))
    again = _msg("/leavefed", chat_id=CHAT2)
    await fh.cmd_leavefed(again, _bot(), session)
    again.answer.assert_awaited_once_with(t("leavefed_done", "en"))


async def test_chatfed_none_and_named(session: AsyncSession) -> None:
    await _seed(session)
    none = _msg("/chatfed", chat_id=-100777)
    await fh.cmd_chatfed(none, session)
    none.answer.assert_awaited_once_with(t("chatfed_none", "en"))
    named = _msg("/chatfed", chat_id=CHAT)
    await fh.cmd_chatfed(named, session)
    named.answer.assert_awaited_once_with(t("chatfed", "en", name="Main", fid=FED))


# ── fedban family ───────────────────────────────────────────────────────────────
async def test_fed_admin_context_refusals(session: AsyncSession) -> None:
    await _seed(session)
    private = _msg("/fban 5", chat_type="private")
    await fh.cmd_fban(private, _bot(), session)
    private.answer.assert_awaited_once_with(t("only_group", "en"))

    unlinked = _msg("/fban 5", chat_id=-100777)
    await fh.cmd_fban(unlinked, _bot(), session)
    unlinked.answer.assert_awaited_once_with(t("chatfed_none", "en"))

    stranger = _msg("/fban 5", uid=TARGET)
    await fh.cmd_fban(stranger, _bot(), session)
    stranger.answer.assert_awaited_once_with(t("fed_not_admin", "en"))


async def test_unfban_removes_ban_everywhere_in_chat(
    session: AsyncSession, bans: dict[str, AsyncMock]
) -> None:
    await _seed(session)
    session.add(FedBan(fed_id=FED, user_id=TARGET, banned_by=OWNER))
    await session.commit()
    m = _msg(f"/unfban {TARGET}")
    await fh.cmd_unfban(m, _bot(), session)
    assert (await session.execute(select(FedBan))).scalars().all() == []
    bans["unban"].assert_awaited_once_with(111222333, CHAT, TARGET)
    m.answer.assert_awaited_once_with(t("unfban_done", "en", user=fh._mention(TARGET, str(TARGET))))


async def test_unfban_without_target(session: AsyncSession, bans: dict[str, AsyncMock]) -> None:
    await _seed(session)
    m = _msg("/unfban")
    await fh.cmd_unfban(m, _bot(), session)
    m.answer.assert_awaited_once_with(t("mod_no_target", "en"))
    bans["unban"].assert_not_awaited()


async def test_fbanlist_counts_fed_bans(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/fbanlist")
    await fh.cmd_fbanlist(m, session)
    m.answer.assert_awaited_once_with(t("fbanlist", "en", n=0))
    session.add(FedBan(fed_id=FED, user_id=TARGET, banned_by=OWNER))
    session.add(FedBan(fed_id=FED, user_id=TARGET + 1, banned_by=OWNER))
    await session.commit()
    m2 = _msg("/fbanlist")
    await fh.cmd_fbanlist(m2, session)
    m2.answer.assert_awaited_once_with(t("fbanlist", "en", n=2))


async def test_fbanstat_clean_and_banned(session: AsyncSession) -> None:
    await _seed(session)
    clean = _msg(f"/fbanstat {TARGET}")
    await fh.cmd_fbanstat(clean, _bot(), session)
    clean.answer.assert_awaited_once_with(
        t("fbanstat_clean", "en", user=fh._mention(TARGET, str(TARGET)))
    )
    session.add(FedBan(fed_id=FED, user_id=TARGET, banned_by=OWNER, reason="spam <x>"))
    await session.commit()
    banned = _msg(f"/fbanstat {TARGET}")
    await fh.cmd_fbanstat(banned, _bot(), session)
    banned.answer.assert_awaited_once_with(
        t(
            "fbanstat_banned",
            "en",
            user=fh._mention(TARGET, str(TARGET)),
            reason=fh._esc("spam <x>"),
        )
    )


async def test_fbanstat_banned_without_reason_shows_dash(session: AsyncSession) -> None:
    await _seed(session)
    session.add(FedBan(fed_id=FED, user_id=TARGET, banned_by=OWNER, reason=None))
    await session.commit()
    m = _msg(f"/fbanstat {TARGET}")
    await fh.cmd_fbanstat(m, _bot(), session)
    m.answer.assert_awaited_once_with(
        t("fbanstat_banned", "en", user=fh._mention(TARGET, str(TARGET)), reason="—")
    )


# ── subscriptions ───────────────────────────────────────────────────────────────
async def test_subfed_rules(session: AsyncSession) -> None:
    await _seed(session)
    usage = _msg("/subfed", chat_id=CHAT)
    await fh.cmd_subfed(usage, _bot(), session)
    usage.answer.assert_awaited_once_with(t("subfed_usage", "en"))

    self_sub = _msg(f"/subfed {FED}", chat_id=CHAT)
    await fh.cmd_subfed(self_sub, _bot(), session)
    self_sub.answer.assert_awaited_once_with(t("fed_not_found", "en"))

    not_owner = _msg(f"/subfed {OTHER_FED}", uid=ADMIN, chat_id=CHAT)
    await fh.cmd_subfed(not_owner, _bot(), session)
    not_owner.answer.assert_awaited_once_with(t("fed_not_owner", "en"))


async def test_subfed_adds_once_and_respects_maximum(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/subfed {OTHER_FED}", chat_id=CHAT)
    await fh.cmd_subfed(m, _bot(), session)
    m.answer.assert_awaited_once_with(t("subfed_done", "en"))
    again = _msg(f"/subfed {OTHER_FED}", chat_id=CHAT)
    await fh.cmd_subfed(again, _bot(), session)
    subs = (await session.execute(select(FedSub).where(FedSub.fed_id == FED))).scalars().all()
    assert len(subs) == 1

    for i in range(fh.MAX_SUBS - 1):
        session.add(FedSub(fed_id=FED, target_fed_id=f"x{i:031d}"))
    await session.commit()
    full = _msg(f"/subfed {TARGET}", chat_id=CHAT)
    await fh.cmd_subfed(full, _bot(), session)
    full.answer.assert_awaited_once_with(t("fed_not_found", "en"))


async def test_unsubfed_removes_subscription(session: AsyncSession) -> None:
    await _seed(session)
    session.add(FedSub(fed_id=FED, target_fed_id=OTHER_FED))
    await session.commit()
    m = _msg(f"/unsubfed {OTHER_FED}", chat_id=CHAT)
    await fh.cmd_unsubfed(m, _bot(), session)
    assert (await session.execute(select(FedSub))).scalars().all() == []
    m.answer.assert_awaited_once_with(t("unsubfed_done", "en"))


async def test_fedsubs_lists_targets(session: AsyncSession) -> None:
    await _seed(session)
    empty = _msg("/fedsubs", chat_id=CHAT)
    await fh.cmd_fedsubs(empty, session)
    empty.answer.assert_awaited_once_with(t("fedsubs_empty", "en"))
    session.add(FedSub(fed_id=FED, target_fed_id=OTHER_FED))
    await session.commit()
    m = _msg("/fedsubs", chat_id=CHAT)
    await fh.cmd_fedsubs(m, session)
    assert m.answer.await_args.args[0] == t(
        "fedsubs_list", "en", items=f"• <code>{OTHER_FED}</code>"
    )


# ── fed admins, stats, log ──────────────────────────────────────────────────────
async def test_fedpromote_then_feddemote(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/fedpromote {TARGET}", chat_id=CHAT)
    await fh.cmd_fedpromote(m, _bot(), session)
    rows = (await session.execute(select(FedAdmin).where(FedAdmin.user_id == TARGET))).all()
    assert len(rows) == 1
    m.answer.assert_awaited_once_with(
        t("fedpromote_done", "en", user=fh._mention(TARGET, str(TARGET)))
    )

    d = _msg(f"/feddemote {TARGET}", chat_id=CHAT)
    await fh.cmd_feddemote(d, _bot(), session)
    rows = (await session.execute(select(FedAdmin).where(FedAdmin.user_id == TARGET))).all()
    assert rows == []
    d.answer.assert_awaited_once_with(
        t("feddemote_done", "en", user=fh._mention(TARGET, str(TARGET)))
    )


async def test_fedpromote_needs_fed_owner(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg(f"/fedpromote {TARGET}", uid=ADMIN, chat_id=CHAT)
    await fh.cmd_fedpromote(m, _bot(), session)
    m.answer.assert_awaited_once_with(t("fed_not_owner", "en"))


async def test_fedstat_reports_counts(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/fedstat", chat_id=CHAT)
    await fh.cmd_fedstat(m, session)
    m.answer.assert_awaited_once_with(
        t("fedinfo", "en", name="Main", fid=FED, owner=OWNER, chats=2, bans=0, subs=0)
    )
    none = _msg("/fedstat", chat_id=-100777)
    await fh.cmd_fedstat(none, session)
    none.answer.assert_awaited_once_with(t("chatfed_none", "en"))


async def test_setfedlog_records_log_chat_for_owner(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/setfedlog", chat_id=CHAT)
    await fh.cmd_setfedlog(m, _bot(), session)
    fed = await session.get(Federation, FED)
    assert fed.log_chat_id == CHAT
    m.answer.assert_awaited_once_with(t("setfedlog_done", "en"))


async def test_setfedlog_refused_for_admin_non_owner(session: AsyncSession) -> None:
    await _seed(session)
    m = _msg("/setfedlog", uid=ADMIN, chat_id=CHAT)
    await fh.cmd_setfedlog(m, _bot(), session)
    fed = await session.get(Federation, FED)
    assert fed.log_chat_id is None
    m.answer.assert_awaited_once_with(t("fed_not_owner", "en"))
