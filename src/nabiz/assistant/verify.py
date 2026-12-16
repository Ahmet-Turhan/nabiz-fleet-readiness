"""Sayı doğrulama (D-075): cevaptaki her sayı, o soruda çağrılan araçların çıktısında (veya soruda, sistem
talimatındaki sabitlerde, önceki doğrulanmış cevaplarda) bulunmalı. Bulunmayan sayılar "doğrulanamadı" listesine girer.
Gösterim farkları tolere edilir: 97.1 = %97,1; 2.63 → 2.6; 0.971 oranı → 97.1; cevaptaki iki doğrulanmış sayının farkı (95.4 − 93.6 = 1.8)."""
from __future__ import annotations

import re
from itertools import combinations
from typing import Any, Iterable

# Kimlik içindeki sayılar atlanır (ESN-40646, TRN-02, WO-3, d214, HPT+LPT, q05); ondalık ayırıcı nokta veya virgül
NUMBER = re.compile(r"(?<![\w\-+.,])[-−]?\d+(?:[.,]\d+)?(?![\w\-]|[.,]\d)")


def numbers_in(text: str) -> list[tuple[str, float]]:
    out = []
    text = text.replace("\u2010", "-").replace("\u2011", "-")     # modelin kullandığı tire türleri (ESN‑40646)
    for m in NUMBER.finditer(text):
        raw = m.group(0)
        out.append((raw, float(raw.replace("−", "-").replace(",", "."))))
    return out


def collect(obj: Any) -> set[float]:
    """Araç çıktısındaki bütün sayılar + listelerin uzunlukları (\"3 motor\" gibi sayımlar için)."""
    found: set[float] = set()

    def walk(x: Any) -> None:
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            found.add(float(x))
        elif isinstance(x, str):
            found.update(v for _, v in numbers_in(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            found.add(float(len(x)))
            for v in x:
                walk(v)
    walk(obj)
    return found


def _decimals(raw: str) -> int:
    raw = raw.replace(",", ".")
    return len(raw.split(".")[1]) if "." in raw else 0


def _matches(value: float, decimals: int, pool: Iterable[float]) -> bool:
    tol = 0.5 * 10 ** -decimals + 1e-9
    for c in pool:
        for v in (c, c * 100) if abs(c) <= 1.0 else (c,):
            if abs(abs(v) - abs(value)) <= tol:
                return True
    return False


def check(answer: str, sources: Iterable[Any], allowed: Iterable[float] = (), anchors: Iterable[float] = ()) -> dict:
    """{"checked": n, "unverified": [metin]}: işaret dikkate alınmaz (−0.9 ile 0.9 aynı; yön metinde).
    Fark ("1.8 puan daha iyi") ancak iki tarafı da cevapta geçen ve doğrulanan sayılardan çıkıyorsa kabul edilir;
    böylece uydurma bir sayı kaynaklardaki rastgele bir farka tesadüfen denk gelemez. anchors (bugünün günü) cevapta
    geçmese de farka katılır: "söküm 11 gün sonra" = planlı gün 223 − gün 212."""
    pool = set(allowed)
    for s in sources:
        pool |= collect(s)
    found = numbers_in(answer)
    direct = [_matches(v, _decimals(raw), pool) for raw, v in found]
    ok_vals = sorted({v for (_, v), d in zip(found, direct) if d} | set(anchors))
    diffs = {round(abs(a - b), 6) for a, b in combinations(ok_vals, 2)}
    unverified = [raw for (raw, v), d in zip(found, direct) if not d and not _matches(v, _decimals(raw), diffs)]
    return {"checked": len(found), "unverified": unverified}
