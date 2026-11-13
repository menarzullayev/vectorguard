"""C1 — interaktiv HTML Widget admin dashboard (Bot API 10.4, raw API).

aiogram 3.31 `sendWidget`/`answerWidgetQuery`ni qamramaydi, shuning uchun ularni
custom `TelegramMethod` sifatida aniqlaymiz (aiogram sessiyasi = to'g'ri SSL/proxy).
Widget faqat shaxsiy chatда ishlaydi (Telegram cheklovi). HTML QuickJS sandbox'ида
ishlaydi: tarmoq yo'q, inline <style>/<script>, TelegramWidget.request(data) orqali
bot bilan aloqa (<=64 bayt), javob <=1024 bayt, 15s ichida answerWidgetQuery shart.
"""

from __future__ import annotations

import json
import logging

from aiogram import Bot
from aiogram.methods.base import TelegramMethod
from aiogram.types import Message

from vectorguard.db.models import Group

log = logging.getLogger(__name__)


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


# HTML — bitta hujjat: inline style + script. __STATE__ send vaqtida JSON bilan
# almashtiriladi. Tugmalar TelegramWidget.request('r:GID' | 'p:LEVEL:GID') yuboradi;
# bot yangi holatni JSON qaytaradi, JS DOM'ni qayta chizadi. Sandbox: form/input yo'q,
# overflow:auto yo'q, vh yo'q, tashqi resurs yo'q.
_HTML = (
    "<style>"
    "*{box-sizing:border-box;margin:0}"
    "body{font:13px -apple-system,system-ui,sans-serif;color:#111;padding:10px;background:#fff}"
    ".t{font-weight:700;font-size:15px;margin-bottom:8px}"
    ".g{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:8px}"
    ".c{background:#f3f4f6;border-radius:9px;padding:9px 4px;text-align:center}"
    ".n{font-size:19px;font-weight:700;color:#111}"
    ".l{font-size:10px;color:#777;margin-top:2px}"
    ".cfg{font-size:11px;color:#555;margin-bottom:9px;line-height:1.6}"
    ".b{display:flex;gap:6px}"
    "button{flex:1;border:0;border-radius:9px;padding:9px;font:inherit;font-weight:600;"
    "background:#2563eb;color:#fff}"
    "button.p{background:#f3f4f6;color:#111}"
    "</style>"
    "<div class='t' id='ti'></div>"
    "<div class='g'>"
    "<div class='c'><div class='n' id='n1'></div><div class='l'>Tasdiqlangan</div></div>"
    "<div class='c'><div class='n' id='n2'></div><div class='l'>Konversiya</div></div>"
    "<div class='c'><div class='n' id='n3'></div><div class='l'>To‘xtatilgan</div></div>"
    "</div>"
    "<div class='cfg' id='cfg'></div>"
    "<div class='b'>"
    "<button id='rf'>\U0001f504</button>"
    "<button class='p' data-p='soft'>\U0001f7e2</button>"
    "<button class='p' data-p='medium'>\U0001f7e1</button>"
    "<button class='p' data-p='strict'>\U0001f534</button>"
    "</div>"
    "<script>"
    "var S=__STATE__;"
    "function r(){"
    "document.getElementById('ti').textContent=S.ti;"
    "document.getElementById('n1').textContent=S.ap;"
    "document.getElementById('n2').textContent=S.cv+'%';"
    "document.getElementById('n3').textContent=S.bs;"
    "document.getElementById('cfg').textContent="
    "'\U0001f6e1 '+(S.ad?'on':'off')+'  ·  \U0001f30a '+S.fm+'  ·  \U0001f510 '+S.cap+'  ·  ⚠ '+S.wl;"
    "}"
    "function q(d){TelegramWidget.request(d).then(function(a){"
    "if(a&&a.result){try{S=JSON.parse(a.result);r();}catch(e){}}},function(e){});}"
    "document.getElementById('rf').onclick=function(){q('r:'+S.g);};"
    "var P=document.querySelectorAll('[data-p]');"
    "for(var i=0;i<P.length;i++){P[i].onclick=(function(p){return function(){q('p:'+p+':'+S.g);};})(P[i].getAttribute('data-p'));}"
    "r();"
    "</script>"
)


def _state(group: Group, stats: dict[str, int]) -> dict[str, object]:
    """Widget uchun ixcham holat (JSON <=1024 bayt bo'lishi uchun qisqa kalitlar)."""
    return {
        "g": str(group.id),
        "ti": (group.title or "")[:48],
        "ap": stats.get("approved", 0),
        "cv": stats.get("conversion", 0),
        "bs": stats.get("bots_stopped", 0),
        "ad": 1 if group.antiad_enabled else 0,
        "fm": group.flood_max if group.flood_max is not None else 12,
        "cap": group.captcha_mode or "slider",
        "wl": group.warn_limit if group.warn_limit is not None else 3,
    }


def _state_json(state: dict[str, object]) -> str:
    # `<` ni < ga aylantiramiz — title ichida </script> bo'lsa ham script buzilmasin.
    return json.dumps(state, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def build_dashboard_html(group: Group, stats: dict[str, int]) -> str:
    return _HTML.replace("__STATE__", _state_json(_state(group, stats)))


async def send_dashboard(
    bot: Bot, chat_id: int, group: Group, stats: dict[str, int]
) -> int | None:
    """Admin DM'iga interaktiv dashboard widget yuboradi. message_id qaytaradi."""
    html = build_dashboard_html(group, stats)
    msg = await bot(SendWidget(chat_id=chat_id, html=html, allow_queries=True))
    return getattr(msg, "message_id", None)


async def handle_widget_query(bot: Bot, wq: dict, session) -> None:  # type: ignore[type-arg]
    """widget_query update'ini qayta ishlaydi: refresh yoki preset → yangi holat JSON.

    Format: `r:GID` (yangilash) yoki `p:LEVEL:GID` (preset). Presser admin ekani
    tekshiriladi (authz). 15s ichida answerWidgetQuery shart, aks holda widget TIMEOUT.
    """
    from vectorguard.bot.handlers.antiad import antiad_cache
    from vectorguard.services.analytics import extended_stats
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
    gid: int | None = None
    level: str | None = None
    if parts[0] == "r" and len(parts) >= 2 and parts[1].lstrip("-").isdigit():
        gid = int(parts[1])
    elif parts[0] == "p" and len(parts) >= 3 and parts[2].lstrip("-").isdigit():
        level, gid = parts[1], int(parts[2])

    if gid is None or uid is None:
        await _answer("{}")
        return

    # Authz — presser guruh admini bo'lishi shart (preset qo'llashdan oldin).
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

    if level in PRESETS:
        apply_preset(group, level)
        await session.commit()
        antiad_cache.invalidate(gid)

    stats = await extended_stats(session, group_id=gid)
    payload = _state_json(_state(group, stats))
    if len(payload.encode("utf-8")) > 1024:  # xavfsizlik: title qisqartirish
        st = _state(group, stats)
        st["ti"] = str(st["ti"])[:20]
        payload = _state_json(st)
    await _answer(payload)
