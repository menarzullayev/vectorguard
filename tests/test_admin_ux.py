"""W7 — Approval bypass + DisableMiddleware + export/import round-trip."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.admin_ux.presentation.handlers import (
    DisableMiddleware,
    _apply_import,
    _build_export,
    disabled_cache,
)
from vectorguard.modules.filters.presentation.handlers import filter_cache, scan
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.db.models import (
    AllowedChannel,
    ApprovedUser,
    BlacklistWord,
    DisabledCommand,
    Group,
    KeywordFilter,
    Lock,
    Note,
    ReportAdmin,
)


def _mk(gid: int, text: str, uid: int = 5) -> Message:
    return Message.model_construct(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=gid, type="supergroup", title="G"),
        from_user=TgUser(id=uid, is_bot=False, first_name="U"),
        text=text,
    )


# ── W7-1 Approval bypass ──────────────────────────────────────────────────────


async def test_approved_user_bypasses_blocklist(session: AsyncSession, mock_bot: AsyncMock):
    gid = -8500
    session.add(Group(id=gid, title="G"))
    session.add(BlacklistWord(group_id=gid, word="spam", match_mode="word"))
    session.add(ApprovedUser(group_id=gid, user_id=5))
    await session.commit()
    filter_cache.invalidate(gid)
    approved_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])  # admin emas
    await scan(_mk(gid, "buy spam now"), mock_bot, session)
    mock_bot.delete_message.assert_not_called()  # approved → o'chirilmaydi


async def test_non_approved_still_blocked(session: AsyncSession, mock_bot: AsyncMock):
    gid = -8510
    session.add(Group(id=gid, title="G"))
    session.add(BlacklistWord(group_id=gid, word="spam", match_mode="word"))
    await session.commit()
    filter_cache.invalidate(gid)
    approved_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.id = 111222333
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    await scan(_mk(gid, "buy spam now"), mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()  # approved emas → o'chiriladi


# ── W7-2 DisableMiddleware ────────────────────────────────────────────────────


async def test_disable_blocks_nonadmin(session: AsyncSession, mock_bot: AsyncMock):
    gid = -8501
    session.add(DisabledCommand(group_id=gid, command="stats"))
    await session.commit()
    disabled_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])  # non-admin
    called = {"h": False}

    async def handler(e: object, d: dict) -> str:
        called["h"] = True
        return "ok"

    msg = _mk(gid, "/stats", uid=5)
    await DisableMiddleware()(handler, msg, {"session": session, "bot": mock_bot})
    assert called["h"] is False  # o'chirilgan → handler chaqirilmadi


async def test_disable_allows_admin(session: AsyncSession, mock_bot: AsyncMock):
    gid = -8502
    session.add(DisabledCommand(group_id=gid, command="stats"))
    await session.commit()
    disabled_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    adm = type("M", (), {"user": SimpleNamespace(id=5)})()
    mock_bot.get_chat_administrators = AsyncMock(return_value=[adm])  # 5 = admin
    called = {"h": False}

    async def handler(e: object, d: dict) -> str:
        called["h"] = True
        return "ok"

    msg = _mk(gid, "/stats", uid=5)
    await DisableMiddleware()(handler, msg, {"session": session, "bot": mock_bot})
    assert called["h"] is True  # admin → o'tadi


async def test_disable_ignores_non_disableable(session: AsyncSession, mock_bot: AsyncMock):
    gid = -8503
    disabled_cache.invalidate(gid)
    called = {"h": False}

    async def handler(e: object, d: dict) -> str:
        called["h"] = True
        return "ok"

    msg = _mk(gid, "/ban 5", uid=5)  # ban DISABLEABLE emas
    await DisableMiddleware()(handler, msg, {"session": session, "bot": mock_bot})
    assert called["h"] is True  # boshqaruv buyrug'i hech qachon bloklanmaydi


# ── W7-4 Export / Import round-trip ───────────────────────────────────────────


async def test_export_import_roundtrip(session: AsyncSession):
    src = Group(
        id=-8600,
        title="Src",
        welcome_message="Hi {mention}",
        warn_limit=5,
        lock_action="ban",
        captcha_mode="math",
    )
    session.add(src)
    session.add(Lock(group_id=-8600, lock_type="url"))
    session.add(BlacklistWord(group_id=-8600, word="spam", match_mode="glob", action="mute"))
    session.add(KeywordFilter(group_id=-8600, keyword="hi", reply="hello", match_mode="word"))
    session.add(Note(group_id=-8600, trigger="rules", content="be nice"))
    await session.commit()

    data = await _build_export(session, src)
    assert data["group"]["warn_limit"] == 5 and data["locks"][0]["type"] == "url"

    dst = Group(id=-8601, title="Dst")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, data)

    assert dst.welcome_message == "Hi {mention}"
    assert dst.lock_action == "ban" and dst.captcha_mode == "math"
    locks = (
        (await session.execute(select(Lock.lock_type).where(Lock.group_id == -8601)))
        .scalars()
        .all()
    )
    assert locks == ["url"]
    bl = (
        (await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == -8601)))
        .scalars()
        .first()
    )
    assert bl is not None and bl.word == "spam" and bl.match_mode == "glob" and bl.action == "mute"
    kf = (
        (await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == -8601)))
        .scalars()
        .first()
    )
    assert kf is not None and kf.keyword == "hi" and kf.reply == "hello"
    nt = (await session.execute(select(Note).where(Note.group_id == -8601))).scalars().first()
    assert nt is not None and nt.trigger == "rules"


# ── Verify regressiyalari (W7) ────────────────────────────────────────────────


def test_extract_cmd_edges():
    from vectorguard.modules.admin_ux.presentation.handlers import _extract_cmd

    assert _extract_cmd("/") is None  # HIGH: bare slash crash yo'q
    assert _extract_cmd("/ ") is None
    assert _extract_cmd("  /stats") == "stats"  # MED: whitespace bypass yo'q
    assert _extract_cmd("\t/report@bot x") == "report"
    assert _extract_cmd("hello") is None


async def test_disable_blocks_caption_command(session: AsyncSession, mock_bot: AsyncMock):
    """MED regressiya: caption-buyruq ('/stats' caption'da) ham bloklanadi."""
    gid = -8520
    session.add(DisabledCommand(group_id=gid, command="stats"))
    await session.commit()
    disabled_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    called = {"h": False}

    async def handler(e: object, d: dict) -> str:
        called["h"] = True
        return "ok"

    msg = Message.model_construct(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=gid, type="supergroup"),
        from_user=TgUser(id=5, is_bot=False, first_name="U"),
        text=None,
        caption="/stats",
    )
    await DisableMiddleware()(handler, msg, {"session": session, "bot": mock_bot})
    assert called["h"] is False  # caption-buyruq ham bloklandi


async def test_import_validates_and_dedupes(session: AsyncSession):
    """MED regressiya: import invalid action/mode'ni tashlaydi + dublikatni dedupe (crash yo'q)."""
    dst = Group(id=-8700, title="D")
    session.add(dst)
    await session.commit()
    data = {
        "blocklist": [{"word": "x", "mode": "<script>", "action": "<b>evil"}],
        "filters": [
            {"keyword": "hi", "reply": "a", "mode": "word"},
            {"keyword": "hi", "reply": "b", "mode": "word"},  # dublikat keyword
        ],
    }
    await _apply_import(session, dst, data)  # IntegrityError bo'lmasligi kerak
    bl = (
        (await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == -8700)))
        .scalars()
        .first()
    )
    assert bl is not None and bl.match_mode == "word" and bl.action is None  # invalidlar tozalandi
    kfs = (
        (await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == -8700)))
        .scalars()
        .all()
    )
    assert len(kfs) == 1  # dublikat dedupe qilindi


async def test_export_import_full_settings_and_children(session: AsyncSession):
    """P1: export/import barcha sozlama maydonlari + child jadvallarni (approved/allowed/
    disabled/report) to'liq qamraydi — VG eksporti haqiqiy backup."""
    src = Group(
        id=-8620,
        title="Src2",
        goodbye_text="bye",
        clean_commands=True,
        admin_error=False,
        anon_admin=True,
        antiad_enabled=True,
        antiad_action="mute",
        antiad_threshold=70,
        antiad_grace_sec=30,
        flood_max=5,
        flood_window=10,
        flood_mute=600,
        flood_action="mute",
        antiraid_auto=True,
        open_captcha=False,
        verify_timeout_min=9,
        verified_tag="OK",
        language="ru",
    )
    session.add(src)
    session.add(ApprovedUser(group_id=-8620, user_id=111))
    session.add(AllowedChannel(group_id=-8620, chat_id=-100222, title="Ch"))
    session.add(DisabledCommand(group_id=-8620, command="stats"))
    session.add(ReportAdmin(group_id=-8620, user_id=333))
    await session.commit()

    data = await _build_export(session, src)
    assert data["version"] == 2
    assert data["group"]["antiad_threshold"] == 70 and data["group"]["language"] == "ru"
    assert data["approved_users"] == [111]
    assert data["disabled_commands"] == ["stats"]
    assert data["report_admins"] == [333]
    assert data["allowed_channels"] == [{"chat_id": -100222, "title": "Ch"}]

    dst = Group(id=-8621, title="Dst2")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, data)

    assert dst.goodbye_text == "bye"
    assert dst.clean_commands is True and dst.admin_error is False and dst.anon_admin is True
    assert dst.antiad_enabled is True and dst.antiad_action == "mute"
    assert dst.antiad_threshold == 70 and dst.antiad_grace_sec == 30
    assert dst.flood_max == 5 and dst.flood_mute == 600 and dst.flood_action == "mute"
    assert dst.antiraid_auto is True and dst.open_captcha is False
    assert dst.verify_timeout_min == 9 and dst.verified_tag == "OK" and dst.language == "ru"
    ap = (
        (await session.execute(select(ApprovedUser.user_id).where(ApprovedUser.group_id == -8621)))
        .scalars()
        .all()
    )
    assert list(ap) == [111]
    ac = (
        (await session.execute(select(AllowedChannel).where(AllowedChannel.group_id == -8621)))
        .scalars()
        .first()
    )
    assert ac is not None and ac.chat_id == -100222 and ac.title == "Ch"
    dc = (
        (
            await session.execute(
                select(DisabledCommand.command).where(DisabledCommand.group_id == -8621)
            )
        )
        .scalars()
        .all()
    )
    assert list(dc) == ["stats"]
    ra = (
        (await session.execute(select(ReportAdmin.user_id).where(ReportAdmin.group_id == -8621)))
        .scalars()
        .all()
    )
    assert list(ra) == [333]


async def test_import_children_dedupe_and_validate(session: AsyncSession):
    """P1 regressiya: child import bool/non-int/dublikatni tozalaydi, cap'ga bo'ysunadi."""
    dst = Group(id=-8720, title="D2")
    session.add(dst)
    await session.commit()
    data = {
        "approved_users": [5, 5, True, "x"],  # dup + bool + non-int → faqat 5
        "allowed_channels": [{"title": "no-id"}, {"chat_id": -1}],  # birinchi (id yo'q) tashlanadi
        "disabled_commands": ["Stats", "stats", 7],  # lowercase dedupe + non-str tashlanadi
        "report_admins": [9, 9],  # dedupe
    }
    await _apply_import(session, dst, data)
    ap = (
        (await session.execute(select(ApprovedUser.user_id).where(ApprovedUser.group_id == -8720)))
        .scalars()
        .all()
    )
    assert list(ap) == [5]
    ac = (
        (await session.execute(select(AllowedChannel).where(AllowedChannel.group_id == -8720)))
        .scalars()
        .all()
    )
    assert len(ac) == 1 and ac[0].chat_id == -1
    dc = (
        (
            await session.execute(
                select(DisabledCommand.command).where(DisabledCommand.group_id == -8720)
            )
        )
        .scalars()
        .all()
    )
    assert list(dc) == ["stats"]
    ra = (
        (await session.execute(select(ReportAdmin.user_id).where(ReportAdmin.group_id == -8720)))
        .scalars()
        .all()
    )
    assert list(ra) == [9]


async def test_export_import_lock_reason_action(session: AsyncSession):
    """P2: per-lock action+reason round-trip; v1 satr-ro'yxat import ham ishlaydi."""
    src = Group(id=-8640, title="S3")
    session.add(src)
    session.add(Lock(group_id=-8640, lock_type="url", action="ban", reason="no links"))
    await session.commit()
    data = await _build_export(session, src)
    assert data["locks"] == [{"type": "url", "action": "ban", "reason": "no links"}]

    dst = Group(id=-8641, title="D3")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, data)
    lk = (await session.execute(select(Lock).where(Lock.group_id == -8641))).scalars().first()
    assert lk is not None and lk.lock_type == "url"
    assert lk.action == "ban" and lk.reason == "no links"

    # v1 orqaga-moslik: oddiy satrlar; invalid action → None
    dst2 = Group(id=-8642, title="D4")
    session.add(dst2)
    await session.commit()
    await _apply_import(session, dst2, {"locks": ["sticker", {"type": "url", "action": "evil"}]})
    rows = (await session.execute(select(Lock).where(Lock.group_id == -8642))).scalars().all()
    by = {r.lock_type: r for r in rows}
    assert set(by) == {"sticker", "url"}
    assert by["sticker"].action is None and by["url"].action is None
