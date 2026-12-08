"""Render the Guardian Owl Telegram sticker pack and custom emoji pack.

    python marketing/stickers/render.py                 # everything
    python marketing/stickers/render.py --pose wave,think --only stickers
    python marketing/stickers/render.py --sheet         # quick contact sheet of key frames (no ffmpeg)

Needs: a Chromium headless shell (CHROME env var, default: the Playwright one), ffmpeg + ffprobe
on PATH (libvpx-vp9), `pip install websockets pillow`.

Output (marketing/stickers/out/, git-ignored):
    stickers/<pose>.webm   512x512 VP9 + alpha, 30 fps, <=3 s, no audio, <=256 KB   (video sticker)
    stickers/<pose>.webp   512x512 static sticker (key frame)
    emoji/<pose>.webm      100x100 VP9 + alpha video custom emoji
    emoji/<pose>.webp      100x100 static custom emoji
    thumb.webp / thumb.webm  100x100 sticker-set thumbnail (<=128 KB static, <=32 KB video)
    report.json            every file checked against the limits below
    review.html            review page (open in a browser before anything is published)

Limits are from core.telegram.org/stickers, /stickers/webm-vp9-encoding and Bot API
setStickerSetThumbnail (read 2026-11-27).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent / "brand"
BUILD = HERE / "build"
OUT = HERE / "out"
POSES = json.loads((HERE / "poses.json").read_text(encoding="utf-8"))
FPS = POSES["fps"]
PERIOD = POSES["period"]
FRAMES = round(PERIOD * FPS)  # 87 frames = 2.9 s, loops seamlessly (renderAt is periodic)

LIMITS = {
    "sticker": {"size": 512, "max_video_bytes": 256 * 1024, "max_static_bytes": 512 * 1024},
    "emoji": {"size": 100, "max_video_bytes": 256 * 1024, "max_static_bytes": 512 * 1024},
    "thumb": {"size": 100, "max_video_bytes": 32 * 1024, "max_static_bytes": 128 * 1024},
    "max_seconds": 3.0,
    "max_fps": 30,
}
# Soft budgets below the hard limits: custom emoji are shown many at once, keep them light.
TARGET_BYTES = {"sticker": 250 * 1024, "emoji": 64 * 1024}
BUDGET = 0.97  # keep a small margin below each byte limit


def _load_browser():
    """Reuse the CDP client from marketing/previews/render.py (own port so both can run)."""
    spec = importlib.util.spec_from_file_location(
        "vg_preview_render", HERE.parent / "previews" / "render.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.PORT = 9336
    return mod.Browser


Browser = _load_browser()


def scene_page(pose: str, mode: str) -> Path:
    data = {
        "owlSvg": (BRAND / "owl.svg").read_text(encoding="utf-8"),
        "pose": pose,
        "mode": mode,
        "period": PERIOD,
    }
    html = (HERE / "sticker.html").read_text(encoding="utf-8")
    html = html.replace("/*DATA*/", "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";")
    path = BUILD / f"{mode}-{pose}.html"
    path.write_text(html, encoding="utf-8")
    return path


async def open_scene(b, pose: str, mode: str, px: int) -> None:
    await b.call(
        "Emulation.setDeviceMetricsOverride", width=px, height=px, deviceScaleFactor=1, mobile=False
    )
    await b.call(
        "Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0}
    )
    await b.call("Page.navigate", url=scene_page(pose, mode).as_uri())
    for _ in range(200):
        await asyncio.sleep(0.05)
        if await b.eval("document.readyState === 'complete' && window.READY === true"):
            return
    raise RuntimeError(f"scene {mode}/{pose} did not load")


async def shoot(b, t: float, path: Path) -> None:
    await b.eval(f"window.renderAt({t:.5f})")
    data = (await b.call("Page.captureScreenshot", format="png"))["data"]
    path.write_bytes(base64.b64decode(data))


def run(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


def encode_webm(seq: Path, dst: Path, max_bytes: int, target_bytes: int | None = None) -> int:
    """VP9 + alpha, 2-pass VBR aimed at the byte budget; lower the bitrate until the file fits.

    Returns the final target bitrate in kbit/s. 2-pass spends the budget where the motion is,
    so busy poses (confetti, pulsing glow) are not starved the way a single CRF starves them.
    """
    target = min(target_bytes or max_bytes, max_bytes) * BUDGET
    kbps = int(target * 8 / PERIOD / 1000 * 0.95)
    log = BUILD / f"2pass-{dst.stem}"
    common = [
        "-framerate",
        str(FPS),
        "-i",
        str(seq / "%04d.png"),
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuva420p",
        "-b:v",
        f"{kbps}k",
        "-deadline",
        "good",
        "-row-mt",
        "1",
        "-auto-alt-ref",
        "0",
        "-r",
        str(FPS),
        "-an",
        "-passlogfile",
        str(log),
    ]
    for _ in range(8):
        common[common.index("-b:v") + 1] = f"{kbps}k"
        run(
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            *common,
            "-pass",
            "1",
            "-cpu-used",
            "4",
            "-f",
            "webm",
            os.devnull,
        )
        run(
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            *common,
            "-pass",
            "2",
            "-cpu-used",
            "1",
            "-metadata:s:v:0",
            "alpha_mode=1",
            str(dst),
        )
        if dst.stat().st_size <= target:
            break
        kbps = int(kbps * target / dst.stat().st_size * 0.95)
    else:
        raise RuntimeError(f"{dst.name}: {dst.stat().st_size} B does not fit {max_bytes} B")
    for f in BUILD.glob(f"2pass-{dst.stem}*"):
        f.unlink()
    return kbps


def encode_webp(png: Path, dst: Path, max_bytes: int) -> int:
    img = Image.open(png).convert("RGBA")
    for q in (95, 90, 85, 80, 70, 60):
        img.save(dst, "WEBP", quality=q, method=6, exact=False)
        if dst.stat().st_size <= max_bytes * BUDGET:
            return q
    raise RuntimeError(f"{dst.name} too large")


async def render_pose(b, pose: dict, mode: str) -> dict:
    px = LIMITS[mode]["size"]
    pid = pose["id"]
    out = OUT / ("stickers" if mode == "sticker" else "emoji")
    out.mkdir(parents=True, exist_ok=True)
    seq = BUILD / f"seq-{mode}-{pid}"
    shutil.rmtree(seq, ignore_errors=True)
    seq.mkdir(parents=True)
    await open_scene(b, pid, mode, px)
    for k in range(FRAMES):
        await shoot(b, k / FPS, seq / f"{k:04d}.png")
    key = seq / "key.png"
    await shoot(b, pose["still"] * PERIOD, key)
    kbps = encode_webm(
        seq, out / f"{pid}.webm", LIMITS[mode]["max_video_bytes"], TARGET_BYTES[mode]
    )
    q = encode_webp(key, out / f"{pid}.webp", LIMITS[mode]["max_static_bytes"])
    if mode == "emoji" and pid == "guard":  # set thumbnail = the guard emoji
        encode_webm(seq, OUT / "thumb.webm", LIMITS["thumb"]["max_video_bytes"])
        encode_webp(key, OUT / "thumb.webp", LIMITS["thumb"]["max_static_bytes"])
    shutil.rmtree(seq, ignore_errors=True)
    print(
        f"  {mode:7} {pid:10} webm {kbps:4} kbps {(out / f'{pid}.webm').stat().st_size // 1024:4} KB  "
        f"webp q{q} {(out / f'{pid}.webp').stat().st_size // 1024:3} KB"
    )
    return {"kbps": kbps, "webp_quality": q}


# ---------------------------------------------------------------------------- checks
def probe(path: Path) -> dict:
    r = run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path))
    return json.loads(r.stdout)


def first_frame_alpha(path: Path, px: int) -> tuple[int, int]:
    """Decode frame 0 with libvpx (keeps alpha); return (corner alpha, max alpha)."""
    r = run(
        "ffmpeg",
        "-v",
        "error",
        "-c:v",
        "libvpx-vp9",
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-",
    )
    a = r.stdout[3::4]
    if len(a) != px * px:
        return (-1, -1)
    return (a[0], max(a))


def check_webm(path: Path, kind: str) -> dict:
    lim = LIMITS[kind]
    info = probe(path)
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    s = v[0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    fps = num / den
    dur = float(info["format"]["duration"])
    size = path.stat().st_size
    corner, amax = first_frame_alpha(path, lim["size"])
    res = {
        "file": path.relative_to(OUT).as_posix(),
        "bytes": size,
        "codec": s["codec_name"],
        "width": s["width"],
        "height": s["height"],
        "fps": round(fps, 3),
        "seconds": round(dur, 3),
        "audio_streams": len(audio),
        "alpha_mode": s.get("tags", {}).get("alpha_mode") or s.get("tags", {}).get("ALPHA_MODE"),
        "corner_alpha": corner,
        "max_alpha": amax,
    }
    side_ok = (
        max(s["width"], s["height"]) == lim["size"]
        if kind == "sticker"
        else (s["width"], s["height"]) == (lim["size"], lim["size"])
    )
    res["checks"] = {
        "container_webm": info["format"]["format_name"].startswith("matroska,webm"),
        "codec_vp9": s["codec_name"] == "vp9",
        "size_px": side_ok,
        "max_3s": dur <= LIMITS["max_seconds"],
        "max_30fps": fps <= LIMITS["max_fps"],
        "no_audio": not audio,
        "bytes": size <= lim["max_video_bytes"],
        "transparent": corner == 0 and amax == 255,
    }
    return res


def check_webp(path: Path, kind: str) -> dict:
    lim = LIMITS[kind]
    img = Image.open(path)
    w, h = img.size
    alpha = img.convert("RGBA").getchannel("A")
    side_ok = (
        max(w, h) == lim["size"] and min(w, h) <= lim["size"]
        if kind == "sticker"
        else (w, h) == (lim["size"],) * 2
    )
    res = {
        "file": path.relative_to(OUT).as_posix(),
        "bytes": path.stat().st_size,
        "width": w,
        "height": h,
        "format": img.format,
    }
    res["checks"] = {
        "format_webp": img.format == "WEBP",
        "size_px": side_ok,
        "bytes": res["bytes"] <= lim["max_static_bytes"],
        "transparent": alpha.getpixel((0, 0)) == 0 and alpha.getextrema()[1] == 255,
    }
    return res


def build_report(poses: list[dict]) -> dict:
    items = []
    for p in poses:
        pid = p["id"]
        row = {
            "id": pid,
            "emoji": p["emoji"],
            "keywords": p["keywords"],
            "name": p["name"],
            "files": [],
        }
        for kind, folder in (("sticker", "stickers"), ("emoji", "emoji")):
            for ext, fn in (("webm", check_webm), ("webp", check_webp)):
                f = OUT / folder / f"{pid}.{ext}"
                if f.exists():
                    row["files"].append({"kind": kind, **fn(f, kind)})
        items.append(row)
    thumbs = [
        fn(OUT / f"thumb.{ext}", "thumb")
        for ext, fn in (("webm", check_webm), ("webp", check_webp))
        if (OUT / f"thumb.{ext}").exists()
    ]
    allf = [f for r in items for f in r["files"]] + thumbs
    failed = [(f["file"], k) for f in allf for k, ok in f["checks"].items() if not ok]
    return {
        "limits": LIMITS,
        "frames": FRAMES,
        "fps": FPS,
        "period": PERIOD,
        "sticker_set": POSES["sticker_set"],
        "emoji_set": POSES["emoji_set"],
        "poses": items,
        "thumbs": thumbs,
        "failed": failed,
        "files_checked": len(allf),
    }


def write_review(report: dict) -> Path:
    html = (HERE / "review.html").read_text(encoding="utf-8")
    html = html.replace(
        "/*DATA*/", "window.REPORT = " + json.dumps(report, ensure_ascii=False) + ";"
    )
    dst = OUT / "review.html"
    dst.write_text(html, encoding="utf-8")
    return dst


# ---------------------------------------------------------------------------- sheet
async def contact_sheet(b, poses: list[dict], mode: str) -> Path:
    px = LIMITS[mode]["size"]
    cells = []
    for p in poses:
        await open_scene(b, p["id"], mode, px)
        for j, ph in enumerate((0.0, 0.25, 0.5, 0.75, p["still"])):
            f = BUILD / f"sheet-{mode}-{p['id']}-{j}.png"
            await shoot(b, ph * PERIOD, f)
            cells.append(f)
    cols = 5
    rows = len(poses)
    cell = px if mode == "emoji" else 256
    sheet = Image.new("RGBA", (cols * cell, rows * cell), (148, 163, 184, 255))
    for i, f in enumerate(cells):
        bg = Image.new(
            "RGBA",
            (cell, cell),
            (241, 245, 249, 255) if (i // cols) % 2 == 0 else (23, 33, 43, 255),
        )
        im = Image.open(f).convert("RGBA").resize((cell, cell), Image.LANCZOS)
        bg.alpha_composite(im)
        sheet.paste(bg, ((i % cols) * cell, (i // cols) * cell))
        f.unlink()
    dst = BUILD / f"sheet-{mode}.png"
    sheet.save(dst)
    return dst


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pose", help="comma-separated pose ids (default: all)")
    ap.add_argument("--only", choices=["stickers", "emoji"])
    ap.add_argument("--sheet", action="store_true", help="contact sheet of key frames only")
    ap.add_argument(
        "--check", action="store_true", help="re-check existing output and rebuild review.html"
    )
    args = ap.parse_args()
    poses = POSES["poses"]
    if args.pose:
        want = args.pose.split(",")
        poses = [p for p in poses if p["id"] in want]
    BUILD.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if not args.check:
        async with Browser() as b:
            if args.sheet:
                for mode in ("sticker", "emoji"):
                    if args.only and mode != args.only.rstrip("s"):
                        continue
                    print(" ", await contact_sheet(b, poses, mode))
                return 0
            for p in poses:
                if args.only != "emoji":
                    await render_pose(b, p, "sticker")
                if args.only != "stickers":
                    await render_pose(b, p, "emoji")
    report = build_report(POSES["poses"])
    (OUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"  review: {write_review(report)}")
    print(f"  checked {report['files_checked']} files, failed: {report['failed'] or 'none'}")
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
