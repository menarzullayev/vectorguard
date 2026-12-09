"""C1 — interaktiv HTML Widget admin dashboard (Bot API 10.4, raw API) — ko'p-guruh + jurnal.

aiogram 3.31 `sendWidget`/`answerWidgetQuery`ni qamramaydi → custom `TelegramMethod`.
Faqat shaxsiy chatда. QuickJS sandbox: tarmoq yo'q, inline <style>/<script>,
TelegramWidget.request(data<=64b) → widget_query → answerWidgetQuery(<=1024b, 15s).
Theme-aware. Sarlavha: ◀/▶ guruh almashish + 👥 a'zolar soni. 3 tab:
📊 Statistika (tiles + 7-kun grafik + mod) · ⚙️ Sozlash (preset/toggle/til) · 📋 Jurnal
(so'nggi moderatsiya hodisalari).
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import Bot
from aiogram.methods.base import TelegramMethod
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.db.models import Group, JoinRequest, ModLog

log = logging.getLogger(__name__)

_TOGGLE_ATTR = {"ad": "antiad_enabled", "fl": "filter_links", "cl": "clean_service"}
_GL_CAP = 8
_EV_CAP = 5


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
    "body{font:13px -apple-system,system-ui,sans-serif;color:var(--fg);background:var(--bg);"
    "padding:11px}"
    ".hd{display:flex;align-items:center;gap:6px;margin-bottom:9px}"
    ".hc{flex:1;min-width:0;text-align:center}"
    ".hd .ti{font-weight:700;font-size:14px;overflow:hidden;text-overflow:ellipsis;"
    "white-space:nowrap}"
    ".hd .mc{font-size:10px;color:var(--hint);margin-top:1px}"
    ".nav{border:0;background:var(--sec);color:var(--fg);border-radius:8px;width:30px;"
    "height:30px;font-size:17px;font-weight:700;flex:none}"
    ".tabs{display:flex;gap:6px;margin-bottom:9px}"
    ".tab{flex:1;padding:7px;border-radius:9px;background:var(--sec);text-align:center;"
    "font-weight:600;font-size:15px;transition:.15s}"
    ".tab.on{background:var(--ac)}"
    ".pane{display:none}.pane.on{display:block}"
    ".g{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:9px}"
    ".c{background:var(--sec);border-radius:10px;padding:9px 4px;text-align:center}"
    ".c .n{font-size:18px;font-weight:700}"
    ".c .l{font-size:9px;color:var(--hint);margin-top:2px}"
    ".ch{display:flex;align-items:flex-end;gap:3px;height:40px;margin-bottom:7px}"
    ".ch .bar{flex:1;background:var(--ac);border-radius:3px 3px 0 0;min-height:3px;transition:.3s}"
    ".mod{font-size:11px;color:var(--hint);text-align:center}"
    ".row{display:flex;gap:6px;margin-bottom:6px}"
    ".b{flex:1;border:0;border-radius:9px;padding:8px;font:inherit;font-weight:600;"
    "background:var(--sec);color:var(--fg);transition:.15s}"
    ".b.sel{background:var(--ac);color:#fff}"
    ".b.rf{background:var(--ac);color:#fff;width:100%}"
    ".chip{flex:1;border:0;border-radius:9px;padding:8px 2px;font:inherit;font-size:11px;"
    "font-weight:600;background:var(--sec);color:var(--fg);transition:.15s}"
    ".chip.on{background:var(--ok);color:#fff}"
    ".jl .e{display:flex;align-items:center;gap:7px;padding:6px 2px;"
    "border-bottom:1px solid var(--sec);font-size:12px}"
    ".jl .ei{font-size:14px;flex:none}"
    ".jl .et{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    ".jl .em{color:var(--hint);font-size:10px;flex:none}"
    ".emp{color:var(--hint);text-align:center;padding:16px;font-size:12px}"
    ".sep{height:7px}"
    "</style>"
    "<div class='hd'>"
    "<button class='nav' id='pv'>‹</button>"
    "<div class='hc'><div class='ti' id='ti'></div><div class='mc' id='mc'></div></div>"
    "<button class='nav' id='nx'>›</button>"
    "</div>"
    "<div class='tabs'>"
    "<div class='tab on' data-t='s'>\U0001f4ca</div>"
    "<div class='tab' data-t='c'>⚙️</div>"
    "<div class='tab' data-t='j'>\U0001f4cb</div>"
    "</div>"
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
    "<div class='pane' id='pj'><div class='jl' id='jl'></div></div>"
    "<div class='sep'></div>"
    "<button class='b rf' id='rf'>\U0001f504 Yangilash</button>"
    "<script>"
    "var S=__STATE__;"
    "var EI={ban:'\U0001f6ab',unban:'♻',mute:'\U0001f507',unmute:'♻',kick:'\U0001f462',warn:'⚠',"
    "autowarn:'⚠',unwarn:'♻',del:'\U0001f5d1',purge:'\U0001f5d1'};"
    "function th(){var t=(window.TelegramWidget&&TelegramWidget.themeParams)||{}"
    ",r=document.documentElement.style;"
    "if(t.bg_color)r.setProperty('--bg',t.bg_color);"
    "if(t.text_color)r.setProperty('--fg',t.text_color);"
    "if(t.hint_color)r.setProperty('--hint',t.hint_color);"
    "if(t.secondary_bg_color)r.setProperty('--sec',t.secondary_bg_color);"
    "if(t.button_color)r.setProperty('--ac',t.button_color);}"
    "function G(x){return document.getElementById(x);}"
    "function jico(a){if(EI[a])return EI[a];if(a.indexOf('ad')===0)return '\U0001f6e1';return '•';}"
    "function render(){"
    "G('ti').textContent=S.ti;G('mc').textContent='\U0001f465 '+S.mc;"
    "G('ap').textContent=S.ap;G('cv').textContent=S.cv+'%';G('bs').textContent=S.bs;"
    "G('md').textContent='\U0001f6ab '+S.bn+'   ⚠ '+S.wn+'   \U0001f507 '+S.mu+'   \U0001f462 '+"
    "S.kk;"
    "var d=S.d7||[],m=1,i;for(i=0;i<d.length;i++)if(d[i]>m)m=d[i];var h='';"
    "for(i=0;i<d.length;"
    "i++)h+=\"<div class='bar' style='height:\"+Math.round(100*d[i]/m)+\"%'></div>\";"
    "G('ch').innerHTML=h;"
    "var ev=S.ev||[],jh='';"
    "if(!ev.length)jh=\"<div class='emp'>Hodisa yo‘q</div>\";"
    "else for(i=0;i<ev.length;"
    "i++)jh+=\"<div class='e'><span class='ei'>\"+jico(ev[i][0])+\"</span><span class='et'>"
    "\"+ev[i][0]+(ev[i][1]?' #'+ev[i][1]:'')+\"</span><span class='em'>\"+ev[i][2]+\"</span></div>"
    '";'
    "G('jl').innerHTML=jh;"
    "var multi=(S.gl&&S.gl.length>1)?'':'none';G('pv').style.display=multi;"
    "G('nx').style.display=multi;"
    "var P=document.querySelectorAll('[data-p]');for(i=0;i<P.length;"
    "i++)P[i].className='b'+(P[i].getAttribute('data-p')===S.lv?' sel':'');"
    "var C=document.querySelectorAll('[data-g]');for(i=0;i<C.length;i++){"
    "var k=C[i].getAttribute('data-g');C[i].className='chip'+(S[k]?' on':'');}"
    "var L=document.querySelectorAll('[data-l]');for(i=0;i<L.length;"
    "i++)L[i].className='b'+(L[i].getAttribute('data-l')===S.lg?' sel':'');"
    "}"
    "function q(d){TelegramWidget.request(d).then(function(a){if(a&&a.result){try{"
    "S=JSON.parse(a.result);render();}catch(e){}}},function(e){});}"
    "function sw(dir){var gl=S.gl||[],idx=-1,i;for(i=0;i<gl.length;"
    "i++)if(gl[i][0]===S.g)idx=i;if(idx<0||gl.length<2)return;"
    "var n=(idx+dir+gl.length)%gl.length;q('r:'+gl[n][0]);}"
    "G('pv').onclick=function(){sw(-1);};G('nx').onclick=function(){sw(1);};"
    "var T=document.querySelectorAll('.tab'),i;"
    "for(i=0;i<T.length;i++)T[i].onclick=(function(el){return function(){for(var j=0;"
    "j<T.length;j++)T[j].className='tab';el.className='tab on';"
    "var t=el.getAttribute('data-t');G('ps').className='pane'+(t==='s'?' on':'');"
    "G('pc').className='pane'+(t==='c'?' on':'');G('pj').className='pane'+(t==='j'?' on':'');"
    "};})(T[i]);"
    "G('rf').onclick=function(){q('r:'+S.g);};"
    "var P=document.querySelectorAll('[data-p]');for(i=0;i<P.length;"
    "i++)P[i].onclick=(function(p){return function(){q('p:'+p+':'+S.g);};}"
    ")(P[i].getAttribute('data-p'));"
    "var C=document.querySelectorAll('[data-g]');for(i=0;i<C.length;"
    "i++)C[i].onclick=(function(k){return function(){q('t:'+k+':'+S.g);};}"
    ")(C[i].getAttribute('data-g'));"
    "var L=document.querySelectorAll('[data-l]');for(i=0;i<L.length;"
    "i++)L[i].onclick=(function(l){return function(){q('l:'+l+':'+S.g);};}"
    ")(L[i].getAttribute('data-l'));"
    "if(window.TelegramWidget&&TelegramWidget.onEvent)TelegramWidget.onEvent('themeChanged',th);"
    "th();render();"
    "</script>"
)


def _active_preset(group: Group) -> str:
    from vectorguard.modules.presets.application.presets import PRESETS

    for level, p in PRESETS.items():
        if (
            group.warn_limit == p.warn_limit
            and group.flood_max == p.flood_max
            and (group.captcha_mode or "math") == p.captcha_mode
            and bool(group.antiad_enabled) == p.antiad_enabled
            and bool(group.filter_links) == p.filter_links
        ):
            return level
    return ""


async def _daily_7d(session: AsyncSession, group_id: int) -> list[int]:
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


async def _recent_events(session: AsyncSession, group_id: int) -> list[list[str]]:
    """So'nggi moderatsiya hodisalari: [[action, target_oxiri, 'MM-DD HH:MM'], ...]."""
    try:
        rows = await session.execute(
            select(ModLog.action, ModLog.target_id, ModLog.created_at)
            .where(ModLog.group_id == group_id)
            .order_by(ModLog.id.desc())
            .limit(_EV_CAP)
        )
        out: list[list[str]] = []
        for action, tid, ts in rows.all():
            if hasattr(ts, "strftime"):
                tstr = ts.strftime("%m-%d %H:%M")
            else:
                tstr = str(ts)[5:16] if ts else ""
            out.append([str(action)[:12], (str(tid)[-6:] if tid else ""), tstr])
        return out
    except Exception:
        return []


async def _admin_group_list(session: AsyncSession, bot: Bot, uid: int) -> list[list[str]]:
    out: list[list[str]] = []
    try:
        res = await session.execute(select(Group).where(Group.bot_present.is_(True)))
        for g in res.scalars().all():
            try:
                m = await bot.get_chat_member(g.id, uid)
            except Exception:
                log.debug("widget member check failed group=%s", g.id, exc_info=True)
                continue
            if m.status in ("administrator", "creator"):
                out.append([str(g.id), (g.title or "")[:14]])
                if len(out) >= _GL_CAP:
                    break
    except Exception:
        log.debug("widget admin group list failed", exc_info=True)
    return out


async def _member_count(bot: Bot, group_id: int) -> int:
    try:
        return int(await bot.get_chat_member_count(group_id))
    except Exception:
        return 0


def _state(
    group: Group,
    stats: dict[str, int],
    daily: list[int],
    mc: int,
    gl: list[list[str]],
    events: list[list[str]],
) -> dict[str, object]:
    return {
        "g": str(group.id),
        "ti": (group.title or "")[:40],
        "mc": mc,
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
        "gl": gl,
        "ev": events,
    }


def _state_json(state: dict[str, object]) -> str:
    return json.dumps(state, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


async def _build_state(
    session: AsyncSession, group: Group, bot: Bot, uid: int
) -> dict[str, object]:
    from vectorguard.shared.application.analytics import extended_stats

    stats = await extended_stats(session, group_id=group.id)
    daily = await _daily_7d(session, group.id)
    mc = await _member_count(bot, group.id)
    gl = await _admin_group_list(session, bot, uid)
    events = await _recent_events(session, group.id)
    state = _state(group, stats, daily, mc, gl, events)
    # Javob <=1024 bayt — bosqichma-bosqich qisqartirish (ev → gl → title).
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["ev"] = events[:3]
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["gl"] = gl[:4]
    if len(_state_json(state).encode("utf-8")) > 1024:
        state["ti"] = str(state["ti"])[:16]
        state["gl"] = []
        state["ev"] = events[:2]
    return state


def _html_from_state(state: dict[str, object]) -> str:
    return _HTML.replace("__STATE__", _state_json(state))


async def send_dashboard(bot: Bot, chat_id: int, group: Group, session: AsyncSession) -> int | None:
    state = await _build_state(session, group, bot, chat_id)
    msg = await bot(SendWidget(chat_id=chat_id, html=_html_from_state(state), allow_queries=True))
    return getattr(msg, "message_id", None)


def build_dashboard_html(group: Group, stats: dict[str, int]) -> str:
    """Test/compat — stats dict'dan HTML (gl/ev bo'sh, mc 0)."""
    return _html_from_state(_state(group, stats, [0] * 7, 0, [], []))


async def handle_widget_query(bot: Bot, wq: dict[str, Any], session: AsyncSession) -> None:
    """widget_query: r:GID (refresh/almashish) · p:LVL:GID · t:FIELD:GID · l:LANG:GID.
    Har amalda target gid uchun admin tekshiriladi. 15s ichida javob."""
    from vectorguard.i18n import SUPPORTED
    from vectorguard.modules.antiad.application.antiad_cache import antiad_cache
    from vectorguard.modules.presets.application.presets import PRESETS, apply_preset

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

    await _answer(_state_json(await _build_state(session, group, bot, uid)))
