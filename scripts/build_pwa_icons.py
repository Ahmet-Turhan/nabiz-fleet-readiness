"""PWA simgelerini üretir (frontend/public/*.png): favicon'daki nabız çizgisi, tema renkleriyle (tokens.css).
Pillow matplotlib ile birlikte gelir; yeni bağımlılık yok. Kullanım: python scripts/build_pwa_icons.py"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "frontend" / "public"
POINTS = [(1, 9), (4, 9), (6, 4), (9, 13), (11, 7), (12, 9), (15, 9)]  # 16'lık ızgara, index.html favicon'u ile aynı


def oklch(lightness: float, chroma: float, hue: float) -> tuple[int, int, int]:
    """OKLCH -> sRGB (0-255)."""
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    lin = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s]
    gamma = lambda x: 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055  # noqa: E731
    return tuple(max(0, min(255, round(255 * gamma(c)))) for c in lin)


PAPER = oklch(0.17, 0.008, 250)   # --color-paper (koyu tema)
ACCENT = oklch(0.82, 0.15, 80)    # --color-accent


def icon(size: int, pad: float) -> Image.Image:
    big = size * 4                                   # 4 kat büyük çiz, küçültünce kenarlar yumuşar
    im = Image.new("RGB", (big, big), PAPER)
    draw = ImageDraw.Draw(im)
    k, o = big * (1 - 2 * pad) / 16, big * pad
    pts = [(o + x * k, o + y * k) for x, y in POINTS]
    w = round(1.8 * k)
    draw.line(pts, fill=ACCENT, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):
        draw.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=ACCENT)
    return im.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    icon(192, 0.12).save(OUT / "icon-192.png")
    icon(512, 0.12).save(OUT / "icon-512.png")
    icon(512, 0.22).save(OUT / "icon-maskable-512.png")  # maskable: güvenli alan için daha geniş kenar
    icon(180, 0.14).save(OUT / "apple-touch-icon.png")
    print("PWA icons:", OUT, "paper #%02x%02x%02x" % PAPER)


if __name__ == "__main__":
    main()
