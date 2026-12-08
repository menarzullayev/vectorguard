"""Contact sheet of rendered frames: python marketing/previews/sheet.py uz [width]."""

import sys
from pathlib import Path

from PIL import Image

out = Path(__file__).resolve().parent / "out" / sys.argv[1]
w = int(sys.argv[2]) if len(sys.argv) > 2 else 360
files = sorted(out.glob("*.png"))
tiles = [
    Image.open(f).convert("RGB").resize((w, int(w * 2532 / 1170)), Image.LANCZOS) for f in files
]
sheet = Image.new("RGB", (w * len(tiles) + 12 * (len(tiles) - 1), tiles[0].height), "#05070d")
for i, t in enumerate(tiles):
    sheet.paste(t, (i * (w + 12), 0))
dest = out.parent / f"sheet-{sys.argv[1]}.png"
sheet.save(dest)
print(dest)
