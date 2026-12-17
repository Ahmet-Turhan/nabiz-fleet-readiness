"""PWA simgelerini üretir (frontend/public/*.png): marka simgesi docs/brand/nabiz-icon.svg'den.
SVG'yi Chrome'un görünmez modu çizer (Pillow SVG okuyamaz). Kullanım: python scripts/build_pwa_icons.py [chrome yolu]"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public"
SVG = ROOT / "docs" / "brand" / "nabiz-icon.svg"
GROUND = "#0B1220"  # marka zemini

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "google-chrome", "chromium", "chromium-browser",
]


def find_chrome() -> str:
    if len(sys.argv) > 1:
        return sys.argv[1]
    for c in CHROME_CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    sys.exit("Chrome not found; pass its path as the first argument")


def render(chrome: str, size: int, scale: float, ground: str | None, out: Path) -> None:
    # scale: simgenin kareye oranı (maskable için güvenli alan bırakmak üzere küçültülür)
    svg = SVG.read_text(encoding="utf-8")
    bg = ground or "transparent"
    inner = round(size * scale)
    svg = svg.replace('width="512" height="512"', f'width="{inner}" height="{inner}"')
    html = (f"<html><body style='margin:0;width:{size}px;height:{size}px;background:{bg};display:grid;"
            f"place-items:center;overflow:hidden'><div style='width:{inner}px;height:{inner}px'>"
            f"{svg}</div></body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "icon.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--default-background-color=00000000", f"--window-size={size},{size}",
                        f"--user-data-dir={tmp}{os.sep}profile", f"--screenshot={out}", page.as_uri()],
                       check=True, capture_output=True, timeout=60)


def main() -> None:
    chrome = find_chrome()
    OUT.mkdir(parents=True, exist_ok=True)
    render(chrome, 192, 1.0, None, OUT / "icon-192.png")
    render(chrome, 512, 1.0, None, OUT / "icon-512.png")
    render(chrome, 512, 0.8, GROUND, OUT / "icon-maskable-512.png")  # maskable: tam zemin + güvenli alan
    render(chrome, 180, 1.0, GROUND, OUT / "apple-touch-icon.png")   # iOS köşeleri kendisi yuvarlar
    print("PWA icons:", OUT)


if __name__ == "__main__":
    main()
