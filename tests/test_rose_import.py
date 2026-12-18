"""P6 — Rose (@MissRose_bot) /export → VectorGuard import adapter."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.admin_ux.application.rose_import import (
    is_rose_export,
    parse_dsl_reason,
    rose_to_import,
)
from vectorguard.modules.admin_ux.presentation.handlers import _apply_import
from vectorguard.shared.infrastructure.db.models import BlacklistWord, Group, Lock, Note


def test_parse_dsl_reason():
    assert parse_dsl_reason("{del}{ban}") == ("ban", None)  # eng kuchlisi
    assert parse_dsl_reason("{tmute 30s} spam") == ("mute", "spam")
    assert parse_dsl_reason("{ Scammer }{del}{ban}") == ("ban", "Scammer")
    assert parse_dsl_reason("Havola tarqatmang {mute1d}") == ("mute", "Havola tarqatmang")
    assert parse_dsl_reason("{tban2h}") == ("ban", None)
    assert parse_dsl_reason("plain text") == (None, "plain text")
    assert parse_dsl_reason("") == (None, None)


def test_is_rose_export():
    assert is_rose_export({"bot_id": 1, "version": 2, "data": {}})
    assert not is_rose_export({"version": 1, "group": {}})  # VG format
    assert not is_rose_export({"data": "x"})


def _rose_sample() -> dict[str, Any]:
    return {
        "bot_id": 609517172,
        "version": 2,
        "data": {
            "admin": {"admin_error_disable": True, "anon_admin": False, "legacy_admin": False},
            "pins": {"antichannelpin": True, "cleanlinked": False},
            "greetings": {
                "welcome": {"text": "Salom {first}"},
                "goodbye": {"text": "Bye"},
                "should_goodbye": True,
                "should_clean": True,
                "mute_mode": "math",
            },
            "rules": {"content": "Be nice", "send_to_chat": True},
            "translations": {"lang": "en-GB"},
            "warns": {"action": "ban", "warn_limit": 3, "action_duration": 0},
            "antiflood": {
                "action": "mute",
                "flood_limit": 5,
                "flood_timer_limit": 10,
                "action_duration": 600,
            },
            "raids": {"raid_mode_auto_limit": 50},
            "clean_service": {
                "service_types": {"join": {"clean": True}, "leave": {"clean": False}}
            },
            "clean_command": {"command_types": {"all": {"clean": False}, "admin": {"clean": True}}},
            "locks": {
                "locks": {
                    "url": {"locked": True, "reason": ""},
                    "invitelink": {"locked": True, "reason": "Havola tarqatmang {mute1d}"},
                    "anonchannel": {"locked": True, "reason": ""},  # VG'da yo'q → tashlanadi
                    "sticker": {"locked": False, "reason": ""},  # locked=False → tashlanadi
                }
            },
            "blocklists": {
                "filters": [
                    {"name": "airdrop", "reason": "{ Scammer so'zi }{del}{tmute 30s}"},
                    {"name": "toncoin", "reason": "{del}{ban}"},
                ]
            },
            "notes": {"notes": [{"name": "check", "text": "https://telegra.ph/x"}]},
            "disabled": {"disabled": ["stats", "report"]},
        },
    }


def test_rose_to_import_structure():
    out = rose_to_import(_rose_sample())
    g = out["group"]
    assert g["admin_error"] is False and g["anon_admin"] is False
    assert g["antichannelpin"] is True and g["cleanlinked"] is False
    assert g["welcome_message"] == "Salom {first}" and g["goodbye_text"] == "Bye"
    assert g["clean_welcome"] is True and g["captcha_mode"] == "math"
    assert g["rules_text"] == "Be nice" and g["language"] == "en"
    assert g["warn_limit"] == 3 and g["warn_action"] == "ban"
    assert g["flood_max"] == 5 and g["flood_window"] == 10 and g["flood_mute"] == 600
    assert g["flood_action"] == "mute" and g["antiraid_auto"] is True
    from vectorguard.shared.domain.clean import COMMAND_BITS, SERVICE_BITS

    assert g["clean_service"] is True and g["clean_service_mask"] == SERVICE_BITS["join"]
    assert g["clean_commands"] is True and g["clean_command_mask"] == COMMAND_BITS["admin"]

    ltypes = {lk["type"] for lk in out["locks"]}
    assert ltypes == {"url", "invitelink"}  # anonchannel + sticker(off) tashlandi
    inv = next(lk for lk in out["locks"] if lk["type"] == "invitelink")
    assert inv["action"] == "mute" and inv["reason"] == "Havola tarqatmang"

    assert [b["word"] for b in out["blocklist"]] == ["airdrop", "toncoin"]
    air = out["blocklist"][0]  # {del}{tmute 30s} → eng kuchlisi mute
    assert air["action"] == "mute" and air["reason"] is not None and "Scammer" in air["reason"]
    assert out["notes"] == [{"trigger": "check", "content": "https://telegra.ph/x"}]
    assert out["disabled_commands"] == ["stats", "report"]


async def test_rose_import_end_to_end(session: AsyncSession):
    """Rose dict → rose_to_import → _apply_import → haqiqiy VG holati."""
    dst = Group(id=-8800, title="Prod")
    session.add(dst)
    await session.commit()
    await _apply_import(session, dst, rose_to_import(_rose_sample()))

    assert dst.welcome_message == "Salom {first}" and dst.antichannelpin is True
    assert dst.flood_max == 5 and dst.captcha_mode == "math" and dst.language == "en"

    locks = {
        lk.lock_type: lk
        for lk in (await session.execute(select(Lock).where(Lock.group_id == -8800)))
        .scalars()
        .all()
    }
    assert set(locks) == {"url", "invitelink"}
    assert (
        locks["invitelink"].action == "mute" and locks["invitelink"].reason == "Havola tarqatmang"
    )

    bl = {
        b.word: b
        for b in (
            await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == -8800))
        )
        .scalars()
        .all()
    }
    assert set(bl) == {"airdrop", "toncoin"}
    assert bl["airdrop"].action == "mute"  # {del}{tmute 30s} → mute
    assert bl["toncoin"].action == "ban"  # {del}{ban} → ban

    notes = (await session.execute(select(Note).where(Note.group_id == -8800))).scalars().all()
    assert len(notes) == 1 and notes[0].trigger == "check"
