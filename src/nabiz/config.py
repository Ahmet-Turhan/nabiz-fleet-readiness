"""Config dosyalarını okuma yardımcıları."""
from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@lru_cache
def load(name: str) -> dict:
    """config/<name>.toml dosyasını sözlük olarak döndürür."""
    return tomllib.loads((ROOT / "config" / f"{name}.toml").read_text(encoding="utf-8"))


def path(rel: str) -> Path:
    """Proje köküne göre yol."""
    return ROOT / rel
