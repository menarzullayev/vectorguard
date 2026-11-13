"""C1 — interaktiv HTML Widget admin dashboard (Bot API 10.4, raw API) — PRO.

aiogram 3.31 `sendWidget`/`answerWidgetQuery`ni qamramaydi → custom `TelegramMethod`
(aiogram sessiyasi = to'g'ri SSL/proxy). Widget faqat shaxsiy chatда. HTML QuickJS
sandbox'ида: tarmoq yo'q, inline <style>/<script>, TelegramWidget.request(data<=64b)
→ widget_query → answerWidgetQuery(<=1024b, 15s ichida). Theme-aware (themeParams).

Dashboard: tab (Statistika / Sozlash). Statistika — tasdiqlangan/konversiya/to'xtatilgan,
7-kunlik grafik, moderatsiya. Sozlash — preset (🟢🟡🔴), toggle (antiad/link/clean),
til (uz/ru/en). Har amal widget_query orqali bajariladi va holat qayta chiziladi.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.methods.base import TelegramMethod
from aiogram.types import Message
from sqlalchemy import func, select

from vectorguard.db.models import Group, JoinRequest

log = logging.getLogger(__name__)

_TOGGLE_ATTR = {"ad": "antiad_enabled", "fl": "filter_links", "cl": "clean_service"}


class SendWidget(TelegramMethod[Message]):
    __returning__ = Message
    __api_method__ = "sendWidget"

    chat_id: int
    html: str
    allow_queries: bool | None = None
    width: int | None = None
    height: int | None = None
    public_data: str | None = None
    chat_data: str | None = None


class AnswerWidgetQuery(TelegramMethod[bool]):
    __returning__ = bool
    __api_method__ = "answerWidgetQuery"

    widget_query_id: str
    data: str | None = None


_HTML = (
    "<style>"
    ":root{--bg:#fff;--fg:#111;--hint:#8a8a8e;--sec:#f1f2f5;--ac:#2563eb;--ok:#059669}"
    "*{box-sizing:border-box;margin:0;-webkit-tap-highlight-color:transparent}"
    "body{font:13px -apple-system,system-ui,sans-serif;color:var(--fg);background:var(--bg);padding:11px}"
    ".hd{display:flex;align-items:center;gap:7px;margin-bottom:9px}"
    ".hd .ic{font-size:17px}"
    ".hd .ti{font-weight:700;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    ".tabs{display:flex;gap:6px;margin-bottom:9px}"
    ".tab{flex:1;padding:7px;border-radius:9px;background:var(--sec);text-align:center;font-weight:600;font-size:12px;transition:.15s}"
    ".tab.on{background:var(--ac);color:#fff}"
    ".pane{display:none}.pane.on{display:block}"
    ".g{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:9px}"
    ".c{background:var(--sec);border-radius:10px;padding:9px 4px;text-align:center}"
    ".c .n{font-size:18px;font-weight:700}"
    ".c .l{font-size:9px;color:var(--hint);margin-top:2px}"
    ".ch{display:flex;align-items:flex-end;gap:3px;height:40px;margin-bottom:7px}"
    ".ch .bar{flex:1;background:var(--ac);border-radius:3px 3px 0 0;min-height:3px;transition:.3s}"
    ".mod{font-size:11px;color:var(--hint);text-align:center}"
    ".row{display:flex;gap:6px;margin-bottom:6px}"
    ".b{flex:1;border:0;border-radius:9px;padding:8px;font:inherit;font-weight:600;background:var(--sec);color:var(--fg);transition:.15s}"
    ".b.sel{background:var(--ac);color:#fff}"
    ".b.rf{background:var(--ac);color:#fff;width:100%}"
    ".chip{flex:1;border:0;border-radius:9px;padding:8px 2px;font:inherit;font-size:11px;font-weight:600;background:var(--sec);color:var(--fg);transition:.15s}"
    ".chip.on{background:var(--ok);color:#fff}"
    ".sep{height:7px}"
    "</style>"
    "<div class='hd'><span class='ic'>\U0001f6e1</span><span class='ti' id='ti'></span></div>"
    "<div class='tabs'><div class='tab on' data-t='s'>\U0001f4ca Statistika</div>"
    "<div class='tab' data-t='c'>⚙ Sozlash</div></div>"
    "<div class='pane on' id='ps'>"
    "<div class='g'>"
    "<div class='c'><div class='n' id='ap'></div><div class='l'>Tasdiqlangan</div></div>"
    "<div class='c'><div class='n' id='cv'></div><div class='l'>Konversiya</div></div>"
    "<div class='c'><div class='n' id='bs'></div><div class='l'>To‘xtatilgan</div></div>"
    "</div>"
    "<div class='ch' id='ch'></div>"
    "<div class='mod' id='md'></div>"
    "</div>"
    "<div class='pane' id='pc'>"
    "<div class='row'>"
    "<button class='b' data-p='soft'>\U0001f7e2</button>"
    "<button class='b' data-p='medium'>\U0001f7e1</button>"
    "<button class='b' data-p='strict'>\U0001f534</button>"
    "</div>"
    "<div class='row'>"
    "<button class='chip' data-g='ad'>\U0001f6e1 Antiad</button>"
    "<button class='chip' data-g='fl'>\U0001f517 Link</button>"
    "<button class='chip' data-g='cl'>\U0001f9f9 Clean</button>"
    "</div>"
    "<div class='row'>"
    "<button class='b' data-l='uz'>\U0001f1fa\U0001f1ff</button>"
    "<button class='b' data-l='ru'>\U0001f1f7\U0001f1fa</button>"
    "<button class='b' data-l='en'>\U0001f1ec\U0001f1e7</button>"
    "</div>"
    "</div>"
    "<div class='sep'></div>"
    "<button class='b rf' id='rf'>\U0001f504 Yangilash</button>"
    "<script>"
    "var S=__STATE__;"
    "function th(){var t=(window.TelegramWidget&&TelegramWidget.themeParams)||{},r=document.documentElement.style;"
    "if(t.bg_color)r.setProperty('--bg',t.bg_color);if(t.text_color)r.setProperty('--fg',t.text_color);"
    "if(t.hint_color)r.setProperty('--hint',t.hint_color);if(t.secondary_bg_color)r.setProperty('--sec',t.secondary_bg_color);"
    "if(t.button_color)r.setProperty('--ac',t.button_color);}"
    "function G(x){return document.getElementById(x);}"
    "function render(){"
    "G('ti').textContent=S.ti;G('ap').textContent=S.ap;G('cv').textContent=S.cv+'%';G('bs').textContent=S.bs;"
    "G('md').textContent='\U0001f6ab '+S.bn+'   ⚠ '+S.wn+'   \U0001f507 '+S.mu+'   \U0001f462 '+S.kk;"
    "var d=S.d7||[],m=1,i;for(i=0;i<d.length;i++)if(d[i]>m)m=d[i];var h='';"
    "for(i=0;i<d.length;i++)h+=\"<div class='bar' style='height:\"+Math.round(100*d[i]/m)+\"%'></div>\";"
    "G('ch').innerHTML=h;"
    "var P=document.querySelectorAll('[data-p]');for(i=0;i<P.length;i++)P[i].className='b'+(P[i].getAttribute('data-p')===S.lv?' sel':'');"
    "var C=document.querySelectorAll('[data-g]');for(i=0;i<C.length;i++){var k=C[i].getAttribute('data-g');C[i].className='chip'+(S[k]?' on':'');}"
    "var L=document.querySelectorAll('[data-l]');for(i=0;i<L.length;i++)L[i].className='b'+(L[i].getAttribute('data-l')===S.lg?' sel':'');"
    "}"
    "function q(d){TelegramWidget.request(d).then(function(a){if(a&&a.result){try{S=JSON.parse(a.result);render();}catch(e){}}},function(e){});}"
    "var T=document.querySelectorAll('.tab'),i;"
    "for(i=0;i<T.length;i++)T[i].onclick=(function(el){return function(){for(var j=0;j<T.length;j++)T[j].className='tab';el.className='tab on';var t=el.getAttribute('data-t');G('ps').className='pane'+(t==='s'?' on':'');G('pc').className='pane'+(t==='c'?' on':'');};})(T[i]);"
    "G('rf').onclick=function(){q('r:'+S.g);};"
    "var P=document.querySelectorAll('[data-p]');for(i=0;i<P.length;i++)P[i].onclick=(function(p){return function(){q('p:'+p+':'+S.g);};})(P[i].getAttribute('data-p'));"
    "var C=document.querySelectorAll('[data-g]');for(i=0;i<C.length;i++)C[i].onclick=(function(k){return function(){q('t:'+k+':'+S.g);};})(C[i].getAttribute('data-g'));"
    "var L=document.querySelectorAll('[data-l]');for(i=0;i<L.length;i++)L[i].onclick=(function(l){return function(){q('l:'+l+':'+S.g);};})(L[i].getAttribute('data-l'));"
    "if(window.TelegramWidget&&TelegramWidget.onEvent)TelegramWidget.onEvent('themeChanged',th);"
    "th();render();"
    "</script>"
)


def _active_preset(group: Group) -> str:
    """Joriy sozlama qaysi presetga mos (highlight uchun); mos kelmasa ''."""
    from vectorguard.services.presets import PRESETS

    for level, p in PRESETS.items():
        if (
            group.warn_limit == p.warn_limit
            and group.flood_max == p.flood_max
            and group.captcha_mode == p.captcha_mode
            and bool(group.antiad_enabled) == p.antiad_enabled
            and bool(group.filter_links) == p.filter_links
        ):
            return level
    return ""


async def _daily_7d(session, group_id: int) -> list[int]:  # type: ignore[type-arg]
    """Oxirgi 7 kun approved join (eskidan yangiga). Xato bo'lsa [0]*7."""
    try:
        start = (datetime.now(UTC) - timedelta(days=6)).date()
        rows = await session.execute(
            select(func.date(JoinRequest.created_at), func.count())
            .where(
                JoinRequest.group_id == group_id,
                JoinRequest.status == "approved",
                func.date(JoinRequest.created_at) >= start.isoformat(),
            )
            .group_by(func.date(JoinRequest.created_at))
        )
        m = {str(d): int(c) for d, c in rows.all()}
        return [m.get((start + timedelta(days=i)).isoformat(), 0) for i in range(7)]
    except Exception:
        return [0] * 7


def _state(group: Group, stats: dict[str, int], daily: list[int]) -> dict[str, object]:
    """Widget uchun ixcham holat (qisqa kalit → JSON <=1024 bayt)."""
    return {
        "g": str(group.id),
        "ti": (group.title or "")[:42],
        "ap": stats.get("approved", 0),
        "cv": stats.get("conversion", 0),
        "bs": stats.get("bots_stopped", 0),
        "bn": stats.get("bans", 0),
        "wn": stats.get("warns", 0),
        "mu": stats.get("mutes", 0),
        "kk": stats.get("kicks", 0),
        "d7": daily,
        "lv": _active_preset(group),
        "ad": 1 if group.antiad_enabled else 0,
        "fl": 1 if group.filter_links else 0,
        "cl": 1 if group.clean_service else 0,
        "lg": group.language or "",
    }


def _state_json(state: dict[str, object]) -> str:
    return json.dumps(state, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


async def _build_state(session, group: Group) -> dict[str, object]:  # type: ignore[type-arg]
    from vectorguard.services.analytics import extended_stats

    stats = await extended_stats(session, group_id=group.id)
    daily = await _daily_7d(session, group.id)
    return _state(group, stats, daily)


def _html_from_state(state: dict[str, object]) -> str:
    js = _state_json(state)
    if len(js.encode("utf-8")) > 1024:  # xavfsizlik — title qisqartirish
        state = dict(state)
        state["ti"] = str(state["ti"])[:16]
        js = _state_json(state)
    return _HTML.replace("__STATE__", js)


async def send_dashboard(bot: Bot, chat_id: int, group: Group, session) -> int | None:  # type: ignore[type-arg]
    """Admin DM'iga interaktiv dashboard widget yuboradi. message_id qaytaradi."""
    state = await _build_state(session, group)
    msg = await bot(SendWidget(chat_id=chat_id, html=_html_from_state(state), allow_queries=True))
    return getattr(msg, "message_id", None)


# Eski API bilan moslik (test): stats dict'dan to'g'ridan HTML.
def build_dashboard_html(group: Group, stats: dict[str, int]) -> str:
    return _html_from_state(_state(group, stats, [0] * 7))


async def handle_widget_query(bot: Bot, wq: dict, session) -> None:  # type: ignore[type-arg]
    """widget_query: refresh / preset / toggle / til → amal + yangi holat JSON.

    Format: r:GID · p:LEVEL:GID · t:FIELD:GID (ad|fl|cl) · l:LANG:GID. Presser admin
    ekani tekshiriladi. 15s ichida answerWidgetQuery shart.
    """
    from vectorguard.bot.handlers.antiad import antiad_cache
    from vectorguard.i18n import SUPPORTED
    from vectorguard.services.presets import PRESETS, apply_preset

    qid = wq.get("id")
    data = str(wq.get("data") or "")
    uid = (wq.get("from") or {}).get("id")

    async def _answer(payload: str) -> None:
        if qid:
            try:
                await bot(AnswerWidgetQuery(widget_query_id=qid, data=payload))
            except Exception:
                log.warning("answerWidgetQuery failed qid=%s", qid)

    parts = data.split(":")
    op = parts[0] if parts else ""
    gid: int | None = None
    arg: str | None = None
    if op == "r" and len(parts) >= 2 and parts[1].lstrip("-").isdigit():
        gid = int(parts[1])
    elif op in ("p", "t", "l") and len(parts) >= 3 and parts[2].lstrip("-").isdigit():
        arg, gid = parts[1], int(parts[2])

    if gid is None or uid is None:
        await _answer("{}")
        return

    try:
        member = await bot.get_chat_member(gid, uid)
        is_admin = member.status in ("administrator", "creator")
    except Exception:
        is_admin = False
    if not is_admin:
        await _answer("{}")
        return

    group = await session.get(Group, gid)
    if group is None:
        await _answer("{}")
        return

    changed = False
    if op == "p" and arg in PRESETS:
        apply_preset(group, arg)
        changed = True
    elif op == "t" and arg in _TOGGLE_ATTR:
        attr = _TOGGLE_ATTR[arg]
        setattr(group, attr, not bool(getattr(group, attr)))
        changed = True
    elif op == "l" and arg in SUPPORTED:
        group.language = arg
        changed = True

    if changed:
        await session.commit()
        antiad_cache.invalidate(gid)

    await _answer(_state_json(await _build_state(session, group)))
