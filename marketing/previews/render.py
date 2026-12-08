"""Render the bot-profile preview set (5 frames + 1 video) for uz/ru/en.

    python marketing/previews/render.py [--lang uz,ru,en] [--only frames|video]

Needs: a Chromium headless shell (CHROME env var, default: the Playwright one), ffmpeg on PATH,
`pip install websockets`. Output: marketing/previews/out/<lang>/{1-video.mp4,2-captcha.png,...}.
Frames are 1170x2532 (390x844 @3x), the video is 1080x1920 (360x640 @3x), 30 fps, no audio.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent / "brand"
BUILD = HERE / "build"
OUT = HERE / "out"
FRAMES = ["captcha", "antiad", "panel", "preset", "langs"]
LANGS = ["uz", "ru", "en"]
FPS = 30
VIDEO_SECONDS = 14.0
DEFAULT_CHROME = Path(os.environ.get("LOCALAPPDATA", "")) / (
    "ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-win64/chrome-headless-shell.exe"
)
PORT = 9334


class Browser:
    """Minimal CDP client over one page of a headless shell."""

    def __init__(self) -> None:
        exe = os.environ.get("CHROME") or str(DEFAULT_CHROME)
        self.profile = tempfile.mkdtemp(prefix="vg-render-")
        self.proc = subprocess.Popen(
            [
                exe,
                f"--remote-debugging-port={PORT}",
                f"--user-data-dir={self.profile}",
                "--hide-scrollbars",
                "--allow-file-access-from-files",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.n = 0

    async def __aenter__(self) -> Browser:
        for _ in range(100):
            try:
                pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))
                url = next(p["webSocketDebuggerUrl"] for p in pages if p["type"] == "page")
                break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("headless shell did not start")
        self.ws = await websockets.connect(url, max_size=256 * 1024 * 1024)
        await self.call("Page.enable")
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.ws.close()
        self.proc.terminate()
        self.proc.wait(10)
        shutil.rmtree(self.profile, ignore_errors=True)

    async def call(self, method: str, **params: object) -> dict:
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    async def eval(self, expr: str) -> object:
        r = await self.call(
            "Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True
        )
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def open(self, html: Path, width: int, height: int) -> None:
        await self.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=3,
            mobile=True,
        )
        await self.call("Page.navigate", url=html.as_uri())
        for _ in range(200):
            await asyncio.sleep(0.05)
            if await self.eval("document.readyState === 'complete' && !!window.READY"):
                break
        await self.eval("window.READY")

    async def shot(self, path: Path) -> None:
        data = (await self.call("Page.captureScreenshot", format="png"))["data"]
        path.write_bytes(base64.b64decode(data))


def page(template: str, data: dict) -> str:
    html = (HERE / template).read_text(encoding="utf-8")
    return html.replace("/*DATA*/", "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";")


def owl_uri() -> str:
    return (
        "data:image/svg+xml;base64," + base64.b64encode((BRAND / "owl.svg").read_bytes()).decode()
    )


async def render_frames(b: Browser, lang: str, copy: dict, stats: dict) -> None:
    out = OUT / lang
    for i, name in enumerate(FRAMES, start=2):
        html = BUILD / f"{lang}-{name}.html"
        html.write_text(
            page(
                "frame.html",
                {
                    "frame": name,
                    "copy": copy[lang],
                    "stats": stats,
                    "owl": owl_uri(),
                    "langIndex": LANGS.index(lang),
                },
            ),
            encoding="utf-8",
        )
        await b.open(html, 390, 844)
        await b.shot(out / f"{i}-{name}.png")
        print(f"  {lang} {i}-{name}.png")


async def render_avatar(b: Browser) -> None:
    await b.call(
        "Emulation.setDeviceMetricsOverride",
        width=640,
        height=640,
        deviceScaleFactor=1,
        mobile=False,
    )
    await b.call("Page.navigate", url=(BRAND / "avatar.html").as_uri())
    await asyncio.sleep(1)
    await b.shot(OUT / "avatar.png")
    print("  avatar.png (640x640)")


async def render_video(b: Browser, lang: str, copy: dict, stats: dict) -> None:
    html = BUILD / f"{lang}-video.html"
    html.write_text(
        page(
            "video.html",
            {
                "copy": copy[lang],
                "stats": stats,
                "owlSvg": (BRAND / "owl.svg").read_text(encoding="utf-8"),
            },
        ),
        encoding="utf-8",
    )
    await b.open(html, 360, 640)
    seq = BUILD / f"seq-{lang}"
    shutil.rmtree(seq, ignore_errors=True)
    seq.mkdir(parents=True)
    total = int(VIDEO_SECONDS * FPS)
    for k in range(total):
        await b.eval(f"window.renderAt({k / FPS:.4f})")
        await b.shot(seq / f"{k:04d}.png")
    mp4 = OUT / lang / "1-video.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            str(FPS),
            "-i",
            str(seq / "%04d.png"),
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-an",
            str(mp4),
        ],
        check=True,
    )
    shutil.rmtree(seq, ignore_errors=True)
    print(f"  {lang} 1-video.mp4 ({mp4.stat().st_size // 1024} KB, {total} frames)")


async def render_stills(b: Browser, lang: str, copy: dict, stats: dict, times: list[float]) -> None:
    """Single video frames for a quick look (no ffmpeg)."""
    html = BUILD / f"{lang}-video.html"
    html.write_text(
        page(
            "video.html",
            {
                "copy": copy[lang],
                "stats": stats,
                "owlSvg": (BRAND / "owl.svg").read_text(encoding="utf-8"),
            },
        ),
        encoding="utf-8",
    )
    await b.open(html, 360, 640)
    for t in times:
        await b.eval(f"window.renderAt({t})")
        await b.shot(BUILD / f"still-{lang}-{t:05.2f}.png")
    print(f"  {lang} stills: {times}")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default=",".join(LANGS))
    ap.add_argument("--only", choices=["frames", "video"])
    ap.add_argument(
        "--stills", help="comma-separated video times (s) to snapshot instead of rendering"
    )
    args = ap.parse_args()
    if args.stills:
        copy = json.loads((HERE / "copy.json").read_text(encoding="utf-8"))
        stats = json.loads((HERE / "stats.json").read_text(encoding="utf-8"))
        BUILD.mkdir(exist_ok=True)
        async with Browser() as b:
            for lang in args.lang.split(","):
                await render_stills(
                    b, lang, copy, stats, [float(x) for x in args.stills.split(",")]
                )
        return
    copy = json.loads((HERE / "copy.json").read_text(encoding="utf-8"))
    stats = json.loads((HERE / "stats.json").read_text(encoding="utf-8"))
    BUILD.mkdir(exist_ok=True)
    async with Browser() as b:
        OUT.mkdir(parents=True, exist_ok=True)
        await render_avatar(b)
        for lang in args.lang.split(","):
            (OUT / lang).mkdir(parents=True, exist_ok=True)
            if args.only != "video":
                await render_frames(b, lang, copy, stats)
            if args.only != "frames":
                await render_video(b, lang, copy, stats)


if __name__ == "__main__":
    asyncio.run(main())
