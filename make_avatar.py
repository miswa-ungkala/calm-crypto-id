"""Draw the Calm Crypto ID avatar: a calm teal wave over a dark disc.

Pure Pillow, deterministic, 512x512 PNG well under the 512 KiB cap.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 512
BG = (13, 27, 38)
TEAL = (45, 212, 191)
PALE = (204, 251, 241)
GOLD = (250, 204, 21)


def main() -> int:
    img = Image.new("RGB", (SIZE, SIZE), BG)
    draw = ImageDraw.Draw(img)
    draw.ellipse([36, 36, SIZE - 36, SIZE - 36], outline=TEAL, width=14)
    # Two sine waves: calm water, the strategy's whole temperament.
    for amp, y0, colour, width in ((52, 300, TEAL, 16), (34, 356, PALE, 10)):
        pts = [(x, y0 + amp * math.sin((x - 70) / 58.0))
               for x in range(78, SIZE - 78)]
        draw.line(pts, fill=colour, width=width, joint="curve")
    # A small rising sun / coin above the waves.
    draw.ellipse([216, 118, 296, 198], fill=GOLD)
    draw.ellipse([238, 140, 274, 176], fill=BG)
    out = Path(__file__).with_name("avatar.png")
    img.save(out, format="PNG", optimize=True)
    print(f"wrote {out} {out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
