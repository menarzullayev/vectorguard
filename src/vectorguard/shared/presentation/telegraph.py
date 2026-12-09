"""Telegraph (telegra.ph) — maxfiylik siyosatini BITTA rich Instant View sahifasida.

Telegram oddiy bot xabari 4096 belgi bilan cheklangan; Telegraph sahifasi 64KB
gacha rich kontent saqlaydi va Telegram uni avtomatik Instant View qiladi
(bitta post, ichida to'liq maqola). Kontent privacy_content'dan (single source).

API: https://telegra.ph/api — faqat access_token kerak (alohida API-key yo'q).
Ruxsat etilgan teglar: a/b/strong/i/em/h3/h4/p/ul/ol/li/blockquote/br/hr/...
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import aiohttp

from vectorguard.shared.presentation import privacy_content as pc

log = logging.getLogger(__name__)

_API = "https://api.telegra.ph"
_AUTHOR = "VectorGuard"
_AUTHOR_URL = "https://t.me/BugVectorNews"
_NEWS = "@BugVectorNews"
_NEWS_URL = "https://t.me/BugVectorNews"

_BOLD_RE = re.compile(r"<b>(.*?)</b>", re.S)

# Telegraph Node: a text string or an element dict {"tag", "attrs", "children"}.
Node = str | dict[str, Any]


def _linkify(text: str) -> list[Node]:
    """@BugVectorNews'ni havolaga aylantiradi, qolgani oddiy matn."""
    if _NEWS not in text:
        return [text] if text else []
    out: list[Node] = []
    parts = text.split(_NEWS)
    for i, part in enumerate(parts):
        if part:
            out.append(part)
        if i < len(parts) - 1:
            out.append({"tag": "a", "attrs": {"href": _NEWS_URL}, "children": [_NEWS]})
    return out


def _inline(text: str) -> list[Node]:
    """Bir qatorli matn → inline Node ro'yxati (<b> → strong, @mention → link)."""
    nodes: list[Node] = []
    pos = 0
    for m in _BOLD_RE.finditer(text):
        if m.start() > pos:
            nodes.extend(_linkify(text[pos : m.start()]))
        nodes.append({"tag": "strong", "children": _linkify(m.group(1)) or [m.group(1)]})
        pos = m.end()
    if pos < len(text):
        nodes.extend(_linkify(text[pos:]))
    return nodes or [text]


def _section_blocks(lang: str, key: str) -> list[Node]:
    """Bo'lim tanasi → blok Node'lar (bullet qatorlar → <ul>, qolgani → <p>)."""
    blocks: list[Node] = []
    bullets: list[str] = []

    def flush() -> None:
        if bullets:
            blocks.append(
                {
                    "tag": "ul",
                    "children": [{"tag": "li", "children": _inline(b)} for b in bullets],
                }
            )
            bullets.clear()

    for raw in pc.section(lang, key).split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("• "):
            bullets.append(line[2:].strip())
        else:
            flush()
            blocks.append({"tag": "p", "children": _inline(line)})
    flush()
    return blocks


def build_content(lang: str) -> list[Node]:
    """To'liq siyosat → Telegraph content (Node array). intro → p, har bo'lim → h4 + tana."""
    content: list[Node] = [{"tag": "p", "children": _inline(pc.section(lang, "intro"))}]
    for key in (*pc.SECTION_ORDER, "footer"):
        content.append({"tag": "h4", "children": [pc.heading(lang, key)]})
        content.extend(_section_blocks(lang, key))
    return content


async def _call(client: aiohttp.ClientSession, method: str, data: dict[str, Any]) -> dict[str, Any]:
    async with client.post(f"{_API}/{method}", data=data, allow_redirects=False) as r:
        if not 200 <= r.status < 300:
            raise RuntimeError(f"telegraph {method} failed: HTTP {r.status}")
        body = await r.read()
    j = json.loads(body)
    if not j.get("ok"):
        raise RuntimeError(f"telegraph {method} failed: {j.get('error')}")
    result: dict[str, Any] = j["result"]
    return result


async def create_account(client: aiohttp.ClientSession) -> str:
    res = await _call(
        client,
        "createAccount",
        {
            "short_name": _AUTHOR,
            "author_name": _AUTHOR,
            "author_url": _AUTHOR_URL,
        },
    )
    return str(res["access_token"])


async def create_page(
    client: aiohttp.ClientSession, token: str, title: str, content: list[Node]
) -> dict[str, Any]:
    return await _call(
        client,
        "createPage",
        {
            "access_token": token,
            "title": title[:256],
            "author_name": _AUTHOR,
            "author_url": _AUTHOR_URL,
            "content": json.dumps(content, ensure_ascii=False),
        },
    )


async def edit_page(
    client: aiohttp.ClientSession, token: str, path: str, title: str, content: list[Node]
) -> dict[str, Any]:
    return await _call(
        client,
        "editPage",
        {
            "access_token": token,
            "path": path,
            "title": title[:256],
            "author_name": _AUTHOR,
            "author_url": _AUTHOR_URL,
            "content": json.dumps(content, ensure_ascii=False),
        },
    )


async def publish_pages(
    token: str | None, existing: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Har til (uz/ru/en) uchun sahifa yaratadi yoki (path bo'lsa) yangilaydi.

    Qaytaradi: {"access_token": tok, "pages": {lang: {"path","url"}}}.
    existing = {lang: {"path","url"}} — berilsa editPage bilan yangilanadi (URL barqaror).
    """
    existing = existing or {}
    timeout = aiohttp.ClientTimeout(total=None, connect=20.0, sock_read=20.0)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as client:
        if not token:
            token = await create_account(client)
        pages: dict[str, Any] = {}
        for lang in ("uz", "ru", "en"):
            title = pc.ui(lang, "menu_title")
            content = build_content(lang)
            path = existing.get(lang, {}).get("path")
            if path:
                res = await edit_page(client, token, path, title, content)
            else:
                res = await create_page(client, token, title, content)
            pages[lang] = {"path": res["path"], "url": res["url"]}
            log.info("telegraph page %s: %s", lang, res["url"])
    return {"access_token": token, "pages": pages}
