"""Rose (@MissRose_bot) /export JSON → VectorGuard import formatiga adapter (pure).

Rose eksporti: ``{bot_id, version, data: {16 modul}}``. Bu yerda faqat VG qo'llab-
quvvatlaydigan sozlamalar ko'chiriladi; qolganlari (reports, legacy_admin, Rose'ga
xos lock turlari) jim e'tiborsiz qoldiriladi. Natija — ``_apply_import`` kutgan dict.
"""

from __future__ import annotations

import re
from typing import Any

from vectorguard.shared.domain.clean import COMMAND_BITS, SERVICE_BITS
from vectorguard.shared.domain.locks import LOCK_ACTIONS, LOCK_TYPES

# Rose reason-DSL amal tokenlari → VG action.
_DSL_ACTION = {
    "del": "delete",
    "delete": "delete",
    "ban": "ban",
    "tban": "ban",
    "kick": "kick",
    "mute": "mute",
    "tmute": "mute",
    "warn": "warn",
}
_DSL_TOKEN_RE = re.compile(r"\{([^}]*)\}")
# Rose bitta reason'da bir nechta amal berishi mumkin ({del}{ban}); VG bitta amal
# qo'llaydi — eng kuchlisini (jazo og'irligi bo'yicha) tanlaymiz.
_SEVERITY = {"delete": 1, "warn": 2, "mute": 3, "kick": 4, "ban": 5}

# Rose lock turi → VG lock turi. "" = VG'da yo'q (tashlanadi); yo'q bo'lsa identik.
_LOCK_MAP = {
    "anonchannel": "",
    "emoji": "customemoji",
    "emojicustom": "customemoji",
    "emojionly": "",
    "bot": "",
    "botlink": "",
    "button": "",
    "comment": "",
    "collage": "album",
    "slideshow": "album",
    "stickeranimated": "sticker",
    "stickerpremium": "sticker",
    "reaction": "",
    "outsidereaction": "",
    "richmessage": "",
    "widget": "",
}
_CAPTCHA_MAP = {"math": "math", "button": "button"}
_LANG_MAP = {"en-gb": "en", "en-us": "en", "en": "en", "ru": "ru", "uz": "uz"}


def parse_dsl_reason(raw: str) -> tuple[str | None, str | None]:
    """Rose reason DSL (``{del}{tmute 30s} matn``) → (action, clean_reason).

    Birinchi tanilgan amal tokeni → action. Amal bo'lmagan qavs ichidagi matn va
    qavslardan tashqaridagi matn birlashib reason bo'ladi.
    """
    action: str | None = None
    reason_parts: list[str] = []
    for m in _DSL_TOKEN_RE.finditer(raw):
        tok = m.group(1).strip()
        if not tok:
            continue
        verb = tok.split()[0].lower()  # {tmute 30s} yoki yopishiq {mute1d}
        matched = next((a for k, a in _DSL_ACTION.items() if verb == k or verb.startswith(k)), None)
        if matched is not None:
            if action is None or _SEVERITY[matched] > _SEVERITY[action]:
                action = matched
        else:
            reason_parts.append(tok)
    outside = _DSL_TOKEN_RE.sub(" ", raw).strip()
    if outside:
        reason_parts.append(outside)
    reason = " ".join(reason_parts).strip()
    return action, (reason or None)


def _map_lock_type(rose_type: str) -> str | None:
    vg = _LOCK_MAP.get(rose_type, rose_type)
    return vg if vg and vg in LOCK_TYPES else None


def is_rose_export(data: dict[str, Any]) -> bool:
    """Dict Rose eksportimi (bizning formatdan farqli)."""
    return isinstance(data.get("data"), dict) and "bot_id" in data and "version" in data


def _rose_clean_mask(typed: dict[str, Any], bits: dict[str, int]) -> tuple[bool, int] | None:
    """Rose {type: {clean: bool}} → (enabled, mask). None = hech narsa tozalanmaydi.

    'all' tozalansa mask=0 (hammasi). VG qamramaydigan tur (videochat) e'tiborsiz.
    """
    cleaned = [t for t, v in typed.items() if isinstance(v, dict) and v.get("clean")]
    if not cleaned:
        return None
    if "all" in cleaned:
        return (True, 0)
    mask = 0
    for t in cleaned:
        mask |= bits.get(t, 0)
    return (True, mask)


def _apply_group(data: dict[str, Any], group: dict[str, Any]) -> None:
    admin = data.get("admin")
    if isinstance(admin, dict):
        if "admin_error_disable" in admin:
            group["admin_error"] = not bool(admin["admin_error_disable"])
        if "anon_admin" in admin:
            group["anon_admin"] = bool(admin["anon_admin"])

    pins = data.get("pins")
    if isinstance(pins, dict):
        if "antichannelpin" in pins:
            group["antichannelpin"] = bool(pins["antichannelpin"])
        if "cleanlinked" in pins:
            group["cleanlinked"] = bool(pins["cleanlinked"])

    greet = data.get("greetings")
    if isinstance(greet, dict):
        w = greet.get("welcome")
        if isinstance(w, dict) and w.get("text"):
            group["welcome_message"] = str(w["text"])
        if "should_welcome" in greet:
            group["welcome_enabled"] = bool(greet["should_welcome"])
        gb = greet.get("goodbye")
        if isinstance(gb, dict) and gb.get("text"):
            group["goodbye_text"] = str(gb["text"])
        if "should_goodbye" in greet:
            group["goodbye_enabled"] = bool(greet["should_goodbye"])
        if "should_clean" in greet:
            group["clean_welcome"] = bool(greet["should_clean"])
        mm = greet.get("mute_mode")
        if isinstance(mm, str) and mm in _CAPTCHA_MAP:
            group["captcha_mode"] = _CAPTCHA_MAP[mm]

    rules = data.get("rules")
    if isinstance(rules, dict) and rules.get("content"):
        group["rules_text"] = str(rules["content"])

    tr = data.get("translations")
    if isinstance(tr, dict) and isinstance(tr.get("lang"), str):
        lang = _LANG_MAP.get(tr["lang"].lower().strip())
        if lang:
            group["language"] = lang

    warns = data.get("warns")
    if isinstance(warns, dict):
        wl = warns.get("warn_limit")
        if isinstance(wl, int) and not isinstance(wl, bool) and wl > 0:
            group["warn_limit"] = wl
        if warns.get("action") in LOCK_ACTIONS:
            group["warn_action"] = warns["action"]

    flood = data.get("antiflood")
    if isinstance(flood, dict):
        fl = flood.get("flood_limit")
        if isinstance(fl, int) and not isinstance(fl, bool) and fl > 0:
            group["flood_max"] = fl
            ftl = flood.get("flood_timer_limit")
            if isinstance(ftl, int) and not isinstance(ftl, bool) and ftl > 0:
                group["flood_window"] = ftl
            ad = flood.get("action_duration")
            if isinstance(ad, int) and not isinstance(ad, bool) and ad > 0:
                group["flood_mute"] = ad
            if flood.get("action") in LOCK_ACTIONS:
                group["flood_action"] = flood["action"]

    raids = data.get("raids")
    if isinstance(raids, dict):
        al = raids.get("raid_mode_auto_limit")
        if isinstance(al, int) and not isinstance(al, bool):
            group["antiraid_auto"] = al > 0

    cs = data.get("clean_service")
    if isinstance(cs, dict) and isinstance(cs.get("service_types"), dict):
        r = _rose_clean_mask(cs["service_types"], SERVICE_BITS)
        if r is not None:
            group["clean_service"], group["clean_service_mask"] = r

    cc = data.get("clean_command")
    if isinstance(cc, dict) and isinstance(cc.get("command_types"), dict):
        r = _rose_clean_mask(cc["command_types"], COMMAND_BITS)
        if r is not None:
            group["clean_commands"], group["clean_command_mask"] = r


def rose_to_import(rose: dict[str, Any]) -> dict[str, Any]:
    """Rose eksport dict'ini VG ``_apply_import`` kutgan dict'ga aylantiradi."""
    data = rose.get("data")
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    group: dict[str, Any] = {}
    _apply_group(data, group)
    if group:
        out["group"] = group

    locks_mod = data.get("locks")
    if isinstance(locks_mod, dict) and isinstance(locks_mod.get("locks"), dict):
        lk: list[dict[str, Any]] = []
        for rtype, info in locks_mod["locks"].items():
            if not (isinstance(info, dict) and info.get("locked")):
                continue
            vg = _map_lock_type(str(rtype))
            if vg is None:
                continue
            raw_reason = str(info.get("reason") or "")
            action, reason = parse_dsl_reason(raw_reason) if raw_reason else (None, None)
            lk.append({"type": vg, "action": action, "reason": reason})
        if lk:
            out["locks"] = lk

    bl_mod = data.get("blocklists")
    if isinstance(bl_mod, dict) and isinstance(bl_mod.get("filters"), list):
        bl: list[dict[str, Any]] = []
        for f in bl_mod["filters"]:
            if not (isinstance(f, dict) and f.get("name")):
                continue
            action, reason = parse_dsl_reason(str(f.get("reason") or ""))
            bl.append({"word": str(f["name"]), "action": action, "reason": reason})
        if bl:
            out["blocklist"] = bl

    notes_mod = data.get("notes")
    if isinstance(notes_mod, dict) and isinstance(notes_mod.get("notes"), list):
        nt: list[dict[str, Any]] = []
        for n in notes_mod["notes"]:
            if isinstance(n, dict) and n.get("name") and n.get("text"):
                nt.append({"trigger": str(n["name"]), "content": str(n["text"])})
        if nt:
            out["notes"] = nt

    dis_mod = data.get("disabled")
    if isinstance(dis_mod, dict) and isinstance(dis_mod.get("disabled"), list):
        cmds = [str(c) for c in dis_mod["disabled"] if isinstance(c, str)]
        if cmds:
            out["disabled_commands"] = cmds

    filt_mod = data.get("filters")
    if isinstance(filt_mod, dict) and isinstance(filt_mod.get("filters"), list):
        fl: list[dict[str, Any]] = []
        for f in filt_mod["filters"]:
            if isinstance(f, dict) and f.get("keyword") and f.get("reply"):
                fl.append({"keyword": str(f["keyword"]), "reply": str(f["reply"])})
        if fl:
            out["filters"] = fl

    return out
