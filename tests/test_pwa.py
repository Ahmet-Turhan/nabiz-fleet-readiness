"""PWA: Chrome'un yükleme şartları (ad, standalone, 192 ve 512 PNG simge) ve index.html bağlantısı."""
import json
from pathlib import Path

from PIL import Image

WEB = Path(__file__).resolve().parents[1] / "frontend"


def test_manifest_meets_install_criteria():
    m = json.loads((WEB / "public" / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["name"] and m["short_name"] == "NABIZ"
    assert m["display"] == "standalone" and m["start_url"] == "/"
    sizes = set()
    for icon in m["icons"]:
        path = WEB / "public" / icon["src"].lstrip("/")
        w, h = Image.open(path).size
        assert icon["sizes"] == f"{w}x{h}" and icon["type"] == "image/png"
        sizes.add(w)
    assert {192, 512} <= sizes
    assert any(i.get("purpose") == "maskable" for i in m["icons"])


def test_index_links_manifest():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<link rel="manifest" href="/manifest.webmanifest"' in html and 'name="theme-color"' in html
