"""Senaryo motoru: baz config'e doğrulanmış değişiklikler uygular ("ne olursa" analizi).

Değişiklik anahtarları:
  - Noktalı yol: "bases.TRN.sorties_per_week", "modules.HPT.lead_time_days", "maintenance.depot_overhaul_days", "costs.unscheduled_removal"
  - "bases.<ID>.spare_engines": üsteki yedek motor sayısı (varsayılan: takılı olmayan bütün havuz motorları;
    havuzdan fazlası olamaz, çünkü her motor N-CMAPSS'teki gerçek bir motora karşılık gelir)
  - Kısayollar: "tempo_factor" (tüm üslerin uçuş temposu), "lead_time_factor" (tüm kitlerin teslim süresi),
    "kit_service_level" (tüm kit stoklarını baz-stok formülüyle yeniden hesaplar)
Sadece config/fleet.toml [scenario].adjustable listesindeki parametreler değiştirilebilir (D-020).
"""
from __future__ import annotations

import copy
import fnmatch
import math

from nabiz import config
from nabiz.errors import NabizError
from nabiz.fleet.generate import validate_capacity

SHORTCUTS = {"tempo_factor", "lead_time_factor", "kit_service_level"}
# Config'te bulunmayan, senaryoda verilebilen üs alanları
OPTIONAL_BASE_KEYS = {"spare_engines"}


class ScenarioError(NabizError):
    """Geçersiz senaryo (kodlu, bkz. nabiz.errors)."""


def poisson_quantile(lam: float, p: float) -> int:
    """P(Poisson(lam) <= k) >= p olan en küçük k."""
    k, term = 0, math.exp(-lam)
    cdf = term
    while cdf < p:
        k += 1
        term *= lam / k
        cdf += term
    return k


def flight_volume(cfg: dict) -> float:
    return sum(b["aircraft"] * b["sorties_per_week"] for b in cfg["bases"])


def base_stock(cfg: dict, service_level: float, base_cfg: dict | None = None) -> dict[str, int]:
    """Her kit için baz-stok: teslim süresi boyunca beklenen talebin service_level yüzdeliği."""
    if not 0 < service_level < 1:
        raise ScenarioError("scenario.service_level_range")
    demand = config.load("simulation")["inventory"]["demand_per_year"]
    scale = flight_volume(cfg) / flight_volume(base_cfg or config.load("fleet"))
    return {k: poisson_quantile(demand[k] * scale * v["lead_time_days"] / 365, service_level)
            for k, v in cfg["modules"].items()}


def stock_investment(cfg: dict) -> float:
    """Baz-stok seviyesindeki kitlerin toplam değeri (göreli birim)."""
    return float(sum(v["initial_stock"] * v["kit_cost"] for v in cfg["modules"].values()))


def _adjustable(path: str, patterns: list[str]) -> bool:
    # bases.TRN.aircraft -> bases.aircraft ; modules.HPT.lead_time_days -> modules.*.lead_time_days
    parts = path.split(".")
    generic = {".".join([parts[0], parts[-1]]) if parts[0] == "bases" and len(parts) == 3 else None,
               ".".join([parts[0], "*", parts[-1]]) if parts[0] == "modules" and len(parts) == 3 else None, path}
    return any(fnmatch.fnmatch(g, p) for g in generic if g for p in patterns)


def _set(cfg: dict, path: str, value: float) -> None:
    parts = path.split(".")
    if parts[0] == "bases":
        node = next((b for b in cfg["bases"] if b["id"] == parts[1]), None)
        if node is None:
            raise ScenarioError("scenario.unknown_base", base=parts[1])
        key = parts[2]
    else:
        node = cfg
        for p in parts[:-1]:
            if p not in node:
                raise ScenarioError("scenario.unknown_param", param=path)
            node = node[p]
        key = parts[-1]
    if key not in node and not (parts[0] == "bases" and key in OPTIONAL_BASE_KEYS):
        raise ScenarioError("scenario.unknown_param", param=path)
    if value < 0:
        raise ScenarioError("scenario.negative", param=path)
    if key in OPTIONAL_BASE_KEYS:
        if not float(value).is_integer():
            raise ScenarioError("scenario.not_integer", param=path)
        node[key] = int(value)
        return
    node[key] = type(node[key])(value) if isinstance(node[key], int) and float(value).is_integer() else value


def apply(overrides: dict[str, float], base_cfg: dict | None = None) -> dict:
    """Baz config'in kopyasına değişiklikleri uygular ve doğrular."""
    base_cfg = base_cfg or config.load("fleet")
    cfg = copy.deepcopy(base_cfg)
    patterns = cfg["scenario"]["adjustable"]
    for path, value in overrides.items():
        if path in SHORTCUTS:
            continue
        if not _adjustable(path, patterns):
            raise ScenarioError("scenario.not_adjustable", param=path)
        _set(cfg, path, value)
    if "tempo_factor" in overrides:
        if overrides["tempo_factor"] <= 0:
            raise ScenarioError("scenario.not_positive", param="tempo_factor")
        for b in cfg["bases"]:
            b["sorties_per_week"] *= overrides["tempo_factor"]
    if "lead_time_factor" in overrides:
        if overrides["lead_time_factor"] <= 0:
            raise ScenarioError("scenario.not_positive", param="lead_time_factor")
        for v in cfg["modules"].values():
            v["lead_time_days"] = max(1, round(v["lead_time_days"] * overrides["lead_time_factor"]))
    if "kit_service_level" in overrides:
        for k, s in base_stock(cfg, overrides["kit_service_level"], base_cfg).items():
            cfg["modules"][k]["initial_stock"] = s
    for b in cfg["bases"]:
        if b["sorties_per_week"] <= 0 or b["aircraft"] < 1:
            raise ScenarioError("scenario.base_not_positive", base=b["id"])
        if not 0 <= b["required_ready_fraction"] <= 1:
            raise ScenarioError("scenario.readiness_range", base=b["id"])
    pool = {c: n for c, n in _pool_per_class().items()}
    try:
        validate_capacity(cfg, pool)
    except NabizError as e:           # aynı kod ve parametrelerle senaryo hatası
        raise ScenarioError(e.code, **e.params) from e
    per_ac = cfg["general"]["engines_per_aircraft"]
    for b in cfg["bases"]:
        if "spare_engines" in b:
            have = spares_available(b, pool, per_ac)
            if b["spare_engines"] > have:
                raise ScenarioError("scenario.spares_range", base=b["id"], have=have)
    return cfg


def spares_available(base: dict, pool: dict[int, int], per_ac: int) -> int:
    """Takılı motorlardan sonra üsün uçuş sınıfı havuzunda kalan motor sayısı (yedek üst sınırı)."""
    return pool.get(base["flight_class"], 0) - base["aircraft"] * per_ac


def _pool_per_class() -> dict[int, int]:
    import pandas as pd
    f = pd.read_csv(config.path(config.load("ml")["features"]["output_csv"]), usecols=["engine_id", "fc"])
    return f.drop_duplicates("engine_id").fc.value_counts().to_dict()
