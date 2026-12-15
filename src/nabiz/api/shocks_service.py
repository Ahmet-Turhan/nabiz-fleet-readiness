"""Şok senaryosu doğrulama ve karşılaştırma (Faz 7, C3). Simülasyondan bağımsız, saf fonksiyonlar."""
from __future__ import annotations

import numpy as np

from nabiz.api.scenarios_service import t_crit
from nabiz.errors import NabizError
from nabiz.simulation.shocks import Shock


def validate(shocks: list[Shock], capacity: dict[str, int], horizon: int, lim: dict) -> None:
    if not 1 <= len(shocks) <= lim["max_shocks"]:
        raise NabizError("shock.count", max=lim["max_shocks"])
    for x in shocks:
        if x.start < 0 or x.duration < 1 or x.end > horizon + 1:
            raise NabizError("shock.window", max=horizon)
        if x.base is not None and x.base not in capacity:
            raise NabizError("scenario.unknown_base", base=x.base)
        if x.kind == "bay_loss":
            if x.base is None:
                raise NabizError("shock.base_required")
            lo, hi = 1, capacity[x.base]
        else:
            lo, hi = lim[f"{x.kind}_min"], lim[f"{x.kind}_max"]
        if not lo <= x.severity <= hi:
            raise NabizError("shock.severity_range", kind=x.kind, min=lo, max=hi)


def _mean(rows: list[dict], key: str) -> np.ndarray:
    return np.mean([r[key] for r in rows], axis=0)


def smooth(v: np.ndarray, days: int = 7) -> np.ndarray:
    """Geriye dönük 7 günlük ortalama (ilk günlerde eldeki günlerle)."""
    c = np.cumsum(np.insert(np.asarray(v, dtype=float), 0, 0.0))
    n = np.minimum(np.arange(1, len(v) + 1), days)
    return (c[1:] - c[np.arange(1, len(v) + 1) - n]) / n


def affected_period(base: np.ndarray, shock: np.ndarray, start: int, tolerance: float,
                    min_run: int = 3) -> tuple[int, int, bool]:
    """Şokun etkisinin görüldüğü dönem. base, shock: seed x gün MC matrisleri (aynı seed'ler, eşleştirilmiş).
    Bir gün etkilenmiş sayılır: 7 günlük ortalamada ortalama fark > tolerance VE fark %95 güvenle sıfırdan büyük
    (10 tekrarın rastgele dalgalanması etki sayılmasın). Dönüş: (ilk etkili gün, ilk toparlanmış gün, yıl içinde
    toparlandı mı). Tedarik şokları stok tamponu yüzünden geç görünür; bu yüzden pencere değil, etki ölçülür."""
    d = np.array([smooth(b) - smooth(x) for b, x in zip(np.atleast_2d(base), np.atleast_2d(shock))])
    m = d.mean(axis=0)
    n = len(d)
    lower = m - (t_crit(n - 1) * d.std(axis=0, ddof=1) / np.sqrt(n) if n > 1 else 0.0)
    ok = [m[k] > tolerance and lower[k] > 0 for k in range(d.shape[1])]
    # tek tük günler etki sayılmaz: en az `min_run` gün art arda
    hit = [k for k in range(start, d.shape[1]) if ok[k] and any(
        all(ok[j] for j in range(a, a + min_run)) for a in range(max(start, k - min_run + 1), min(k, d.shape[1] - min_run) + 1))]
    if not hit:
        return start, start, True
    end = hit[-1] + 1
    return hit[0], end, end < d.shape[1]


def compare(base: list[dict], shock: list[dict], shocks: list[Shock], tolerance: float) -> dict:
    """Aynı seed'lerle normal ve şoklu koşuların günlük filo MC eğrileri ve özetleri."""
    b, s = _mean(base, "daily_mc"), _mean(shock, "daily_mc")
    p10 = np.quantile([r["daily_mc"] for r in shock], 0.10, axis=0)
    first = min(x.start for x in shocks)
    start, end, recovered = affected_period(np.array([r["daily_mc"] for r in base]),
                                            np.array([r["daily_mc"] for r in shock]), first, tolerance)
    per = slice(start, max(end, start + 1))
    lost = lambda rows: float(np.mean([sum(r["daily_nmcm"]) + sum(r["daily_nmcs"]) for r in rows]))
    nm = lambda rows, k: float(np.mean([sum(r[k][per]) for r in rows]))
    kpi = lambda rows, k: float(np.mean([r[k] for r in rows]))
    return {
        "replications": len(shock),
        "shock_window": {"start": first, "end": max(x.end for x in shocks)},
        "affected": {"start": start, "end": end, "days": end - start, "recovered": recovered},
        # grafik için 7 günlük ortalama (tek günlük değerler 10 tekrarda bile dalgalı)
        "daily": {"smoothing_days": 7, "base_mc": np.round(smooth(b), 4).tolist(),
                  "shock_mc": np.round(smooth(s), 4).tolist(), "shock_mc_p10": np.round(smooth(p10), 4).tolist()},
        "summary": {
            "year_mc": {"base": kpi(base, "readiness_mean"), "shock": kpi(shock, "readiness_mean")},
            "affected_mc": {"base": float(b[per].mean()), "shock": float(s[per].mean())},
            "lowest_mc": {"base": float(b.min()), "shock": float(s.min()), "day": int(s.argmin())},
            "lost_aircraft_days": {"base": lost(base), "shock": lost(shock)},
            "affected_nmcm_days": {"base": nm(base, "daily_nmcm"), "shock": nm(shock, "daily_nmcm")},
            "affected_nmcs_days": {"base": nm(base, "daily_nmcs"), "shock": nm(shock, "daily_nmcs")},
            "unscheduled_removals": {"base": kpi(base, "unscheduled_removals"), "shock": kpi(shock, "unscheduled_removals")},
            "total_cost": {"base": kpi(base, "total_cost"), "shock": kpi(shock, "total_cost")},
        },
    }
