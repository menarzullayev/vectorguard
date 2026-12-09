"""Shared welcome delivery and the admin dashboard widget (shared/application).

Welcome (deliver_welcome): the caption for text and media welcomes, the greeting prefix when the
text has none, the {count} filling, the clean-welcome replacement of the previous message, and
the member tag.

Widget: the data loaders (7-day approvals, recent moderation events, admin groups, member count),
the dashboard send, and the widget query handler (refresh, preset, toggle, language). Each query
is checked for an admin-only change and for the answer payload. Telegram calls are replaced by
fakes.
"""

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.dashboard.presentation import widget_query
from vectorguard.shared.application.presets import PRESETS
from vectorguard.shared.infrastructure import widgets as widgets_inf
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest, ModLog
from vectorguard.shared.presentation import welcome as wlc
from vectorguard.shared.presentation import widgets as widgets_pres

GID = -1005600
ADMIN = 5601
PLAIN = 5602
MEMBER = {
    "id": 5603,
    "first_name": "Ann",
    "last_name": None,
    "username": "ann",
    "language_code": "en",
}


@pytest.fixture
def bot() -> AsyncMock:
    b = AsyncMock()
    b.id = 111222333
    b.get_chat_member_count = AsyncMock(return_value=42)

    async def member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


async def _group(session: AsyncSession, **fields: Any) -> Group:
    group = Group(id=GID, title="Garden", bot_present=True, **fields)
    session.add(group)
    await session.commit()
    return group


def _sent_answers(bot: AsyncMock) -> list[str]:
    return [
        c.args[0].data
        for c in bot.await_args_list
        if type(c.args[0]).__name__ == "AnswerWidgetQuery"
    ]


# ── welcome delivery ────────────────────────────────────────────────────────────


async def test_deliver_welcome_without_a_group_sends_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    send = AsyncMock()
    monkeypatch.setattr(wlc, "send_welcome", send)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), None)
    send.assert_not_awaited()


async def test_text_welcome_gets_the_greeting_prefix_when_the_text_has_none(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(session, welcome_message="Read the rules", clean_welcome=False)
    send = AsyncMock(return_value=None)
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    caption = send.await_args.args[2]
    assert "Read the rules" in caption
    assert "tg://user?id=5603" in caption


async def test_welcome_with_a_greeting_keeps_only_the_filled_text(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(
        session, welcome_message="Hello {first}, welcome to {title}", clean_welcome=False
    )
    send = AsyncMock(return_value=None)
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    caption = send.await_args.args[2]
    assert "Ann" in caption and "Garden" in caption


async def test_count_filling_reads_the_member_count(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(session, welcome_message="You are member {count}", clean_welcome=False)
    send = AsyncMock(return_value=None)
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "get_bot", lambda bot_id: bot)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    assert "member 42" in send.await_args.args[2]


async def test_media_welcome_sends_the_saved_media(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(
        session, welcome_media_id="file-1", welcome_media_type="photo", clean_welcome=False
    )
    send = AsyncMock(return_value=None)
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    assert send.await_args.kwargs == {"media_id": "file-1", "media_type": "photo"}


async def test_clean_welcome_deletes_the_previous_welcome(
    session: AsyncSession, bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(session, welcome_message="Hi", clean_welcome=True)
    sent = iter([SimpleNamespace(message_id=701), SimpleNamespace(message_id=702)])
    send = AsyncMock(side_effect=lambda *a, **k: next(sent))
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "get_bot", lambda bot_id: bot)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    wlc._last_welcome.pop(GID, None)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    bot.delete_message.assert_not_awaited()  # first welcome: nothing to replace
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    bot.delete_message.assert_awaited_once_with(GID, 701)
    assert wlc._last_welcome[GID] == 702


async def test_verified_tag_is_applied_to_the_new_member(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = await _group(session, verified_tag="Trusted", clean_welcome=False)
    send = AsyncMock(return_value=None)
    tag = AsyncMock(return_value=True)
    monkeypatch.setattr(wlc, "send_welcome", send)
    monkeypatch.setattr(wlc, "branding_enabled", lambda g: False)
    import vectorguard.shared.infrastructure.member_tags as member_tags

    monkeypatch.setattr(member_tags, "tag_member", tag)
    await wlc.deliver_welcome(1, GID, dict(MEMBER), group)
    tag.assert_awaited_once_with(1, GID, 5603, "Trusted")


# ── widget data loaders ─────────────────────────────────────────────────────────


async def test_daily_approvals_count_only_approved_requests(session: AsyncSession) -> None:
    from datetime import UTC, datetime

    await _group(session)
    now = datetime.now(UTC)
    session.add_all(
        [
            JoinRequest(
                group_id=GID,
                bot_id=1,
                user_id=1,
                nonce="n1",
                full_name="a",
                status="approved",
                created_at=now,
            ),
            JoinRequest(
                group_id=GID,
                bot_id=1,
                user_id=2,
                nonce="n2",
                full_name="b",
                status="approved",
                created_at=now,
            ),
            JoinRequest(
                group_id=GID,
                bot_id=1,
                user_id=3,
                nonce="n3",
                full_name="c",
                status="declined",
                created_at=now,
            ),
        ]
    )
    await session.commit()
    series = await widgets_inf._daily_7d(session, GID)
    assert len(series) == 7
    assert series[-1] == 2


async def test_recent_events_are_newest_first_and_shortened(session: AsyncSession) -> None:
    await _group(session)
    session.add_all(
        [
            ModLog(group_id=GID, actor_id=ADMIN, target_id=1234567, action="ban"),
            ModLog(group_id=GID, actor_id=ADMIN, target_id=None, action="purge"),
        ]
    )
    await session.commit()
    events = await widgets_inf._recent_events(session, GID)
    assert [e[0] for e in events] == ["purge", "ban"]
    assert events[1][1] == "234567"  # last six digits of the target


async def test_admin_group_list_keeps_admin_groups_and_truncates_titles(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    session.add(Group(id=GID - 1, title="A very long group title here", bot_present=True))
    await session.commit()
    groups = await widgets_inf._admin_group_list(session, bot, ADMIN)
    assert [g[0] for g in groups] == [str(GID), str(GID - 1)]
    assert groups[1][1] == "A very long gr"  # 14 characters
    assert await widgets_inf._admin_group_list(session, bot, PLAIN) == []


async def test_member_count_falls_back_to_zero_on_error(bot: AsyncMock) -> None:
    assert await widgets_inf._member_count(bot, GID) == 42
    bot.get_chat_member_count = AsyncMock(side_effect=RuntimeError("down"))
    assert await widgets_inf._member_count(bot, GID) == 0


# ── dashboard send ──────────────────────────────────────────────────────────────


async def test_send_dashboard_posts_a_widget_with_queries_enabled(
    session: AsyncSession, bot: AsyncMock
) -> None:
    group = await _group(session)
    bot.return_value = SimpleNamespace(message_id=77)
    result = await widgets_pres.send_dashboard(bot, ADMIN, group, session)
    assert result == 77
    method = bot.await_args.args[0]
    assert type(method).__name__ == "SendWidget"
    assert method.chat_id == ADMIN and method.allow_queries is True
    assert "Garden" in method.html


# ── widget query handler ────────────────────────────────────────────────────────


async def test_widget_refresh_by_admin_answers_with_state(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    await widget_query.handle_widget_query(
        bot, {"id": "q1", "data": f"r:{GID}", "from": {"id": ADMIN}}, session
    )
    (payload,) = _sent_answers(bot)
    state = json.loads(payload)
    assert state["ti"] == "Garden"


async def test_widget_query_from_a_non_admin_gets_empty_answer(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session, warn_limit=3)
    await widget_query.handle_widget_query(
        bot, {"id": "q2", "data": f"p:strict:{GID}", "from": {"id": PLAIN}}, session
    )
    assert _sent_answers(bot) == ["{}"]
    group = await session.get(Group, GID)
    assert group.warn_limit == 3


async def test_widget_preset_by_admin_applies_it(session: AsyncSession, bot: AsyncMock) -> None:
    group = await _group(session, warn_limit=99)
    await widget_query.handle_widget_query(
        bot, {"id": "q3", "data": f"p:strict:{GID}", "from": {"id": ADMIN}}, session
    )
    assert group.warn_limit == PRESETS["strict"].warn_limit
    assert _sent_answers(bot)[0] != "{}"


async def test_widget_toggle_flips_the_setting(session: AsyncSession, bot: AsyncMock) -> None:
    group = await _group(session, antiad_enabled=False)
    await widget_query.handle_widget_query(
        bot, {"id": "q4", "data": f"t:ad:{GID}", "from": {"id": ADMIN}}, session
    )
    assert group.antiad_enabled is True


async def test_widget_language_sets_the_group_language(
    session: AsyncSession, bot: AsyncMock
) -> None:
    group = await _group(session)
    await widget_query.handle_widget_query(
        bot, {"id": "q5", "data": f"l:uz:{GID}", "from": {"id": ADMIN}}, session
    )
    assert group.language == "uz"


async def test_widget_unknown_operation_changes_nothing(
    session: AsyncSession, bot: AsyncMock
) -> None:
    group = await _group(session, antiad_enabled=False)
    await widget_query.handle_widget_query(
        bot, {"id": "q6", "data": f"x:ad:{GID}", "from": {"id": ADMIN}}, session
    )
    assert group.antiad_enabled is False
    assert _sent_answers(bot) == ["{}"]


async def test_widget_query_without_a_user_gets_empty_answer(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await _group(session)
    await widget_query.handle_widget_query(bot, {"id": "q7", "data": f"r:{GID}"}, session)
    assert _sent_answers(bot) == ["{}"]


async def test_widget_for_a_missing_group_gets_empty_answer(
    session: AsyncSession, bot: AsyncMock
) -> None:
    await widget_query.handle_widget_query(
        bot, {"id": "q8", "data": f"r:{GID}", "from": {"id": ADMIN}}, session
    )
    assert _sent_answers(bot) == ["{}"]
    assert await session.scalar(select(func.count()).select_from(Group)) == 0
