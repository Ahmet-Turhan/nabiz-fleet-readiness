"""API'nin veri katmanı.

- Gösterim verileri (motor, tahmin, SHAP, sensör trendleri) SQL Server'dan bir kez okunur ve bellekte tutulur.
- Gün N durumu: önerilen politikayla, sabit seed'le gün 0'dan N'e simülasyon (durumsuz zaman kontrolü, D-023).
  Sonuçlar önbelleğe alınır; aynı gün için simülasyon tekrar çalışmaz.
Gerçek değerler (engine_truth) okunmaz: API onları bilemez.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from nabiz import config
from nabiz.db.connection import get_engine
from nabiz.optimization.cpsat import CpSatPolicy, default_policy
from nabiz.optimization.policy import EngineView, RuleBasedPolicy, risk_class
from nabiz.simulation import runner
from nabiz.simulation.data import FleetData
from nabiz.simulation.model import FleetSimulation, SimResult

STATIC_TABLES = ["base", "aircraft", "engine", "module_kit", "fault_mode_kit", "prediction",
                 "prediction_explanation", "engine_flight"]


@dataclass
class Static:
    base: pd.DataFrame
    aircraft: pd.DataFrame
    engine: pd.DataFrame
    module_kit: pd.DataFrame
    fault_mode_kit: pd.DataFrame
    prediction: pd.DataFrame              # index (engine_id, flight_no)
    explanation: pd.DataFrame             # index (engine_id, flight_no)
    engine_flight: pd.DataFrame           # index (engine_id, flight_no)
    fault_columns: dict[str, str]         # arıza modu -> olasılık sütunu


@lru_cache(maxsize=1)
def static() -> Static:
    with get_engine().connect() as c:
        t = {n: pd.read_sql(f"SELECT * FROM dbo.{n}", c) for n in STATIC_TABLES}
    return Static(t["base"], t["aircraft"], t["engine"], t["module_kit"], t["fault_mode_kit"],
                  t["prediction"].set_index(["engine_id", "flight_no"]).sort_index(),
                  t["prediction_explanation"].set_index(["engine_id", "flight_no"]).sort_index(),
                  t["engine_flight"].set_index(["engine_id", "flight_no"]).sort_index(),
                  config.load("fleet")["output"]["fault_mode_columns"])


@lru_cache(maxsize=1)
def fleet_data() -> FleetData:
    return runner.load_data()


def horizon() -> int:
    return config.load("simulation")["run"]["horizon_days"]


def recommended_policy() -> CpSatPolicy:
    q = config.load("kpi")["prediction"]["rul_lower_quantile"]
    return default_policy(config.load("fleet"), config.load("simulation")["optimization"], q)


@dataclass
class DayState:
    day: int
    sim: FleetSimulation
    result: SimResult


@lru_cache(maxsize=32)
def day_state(day: int) -> DayState:
    """Gün N'in sonundaki filo durumu (önerilen politika, sabit seed)."""
    day = max(0, min(day, horizon()))
    sim = FleetSimulation(fleet_data(), recommended_policy(), runner.settings(), config.load("api")["time"]["seed"])
    return DayState(day, sim, sim.run(until_day=day))


def rate(base_id: str) -> float:
    b = static().base.set_index("base_id").loc[base_id]
    return float(b.sorties_per_week) / 7


def hours_per_flight(base_id: str) -> float:
    """Uçuş saati (FH) dönüşümü: üssün uçuş sınıfı aralığının ortası (config/fleet.toml hours_per_sortie)."""
    return float(static().base.set_index("base_id").loc[base_id].hours_per_sortie)


@lru_cache(maxsize=1)
def serials() -> dict[str, str]:
    """engine_id (iç anahtar) -> kurgusal seri numarası (görünen kimlik, D-061)."""
    e = static().engine
    return dict(zip(e.engine_id, e.serial_number))


def resolve_engine(key: str) -> str | None:
    """Seri numarası veya engine_id kabul eder; iç anahtarı döndürür."""
    if key in serials():
        return key
    return {s: e for e, s in serials().items()}.get(key.upper())


def prediction_row(engine_id: str, flown: int) -> pd.Series:
    return static().prediction.loc[(engine_id, max(flown, 1))]


def diagnosis(p: pd.Series) -> dict:
    """Arıza teşhisi: olasılıklar her zaman; tek bir mod sadece bozulma izi varsa gösterilir."""
    cfg = config.load("api")["diagnosis"]
    probs = {mode: round(float(p[col]), 3) for mode, col in static().fault_columns.items()}
    has_signature = float(p.rul_mid) <= cfg["min_signature_rul_mid"]
    return {"probabilities": probs,
            "predicted_mode": p.predicted_fault_mode if has_signature else None,
            "confidence": round(float(p.predicted_fault_prob), 3),
            "status": ("no_clear_signature" if not has_signature else
                       "low_confidence" if p.predicted_fault_prob < cfg["low_confidence_prob"] else "diagnosed")}


def kits_for(mode: str) -> list[str]:
    fmk = static().fault_mode_kit
    return fmk[fmk.fault_mode == mode].kit_id.tolist()


def parts_risk(mode: str, days_left: float, st: DayState) -> list[str]:
    """K4b: tahmin edilen arıza modunun kitlerinden stoğu 0 olup söküme yetişmeyecek olanlar."""
    lead = static().module_kit.set_index("kit_id").lead_time_days
    return [k for k in kits_for(mode) if st.sim.kits[k].level == 0 and lead[k] > days_left]


def top_reasons(engine_id: str, flown: int, n: int | None = None) -> list[dict]:
    from nabiz.api.labels import describe, parts
    n = n or config.load("api")["explanations"]["top_reasons"]
    ex = static().explanation.loc[(engine_id, max(flown, 1))].sort_values("rank").head(n)
    return [{"feature": r.feature, "label": describe(r.feature), "label_parts": parts(r.feature), "shap_flights": round(float(r.shap_value), 2),
             "effect": "shortens remaining life" if r.shap_value < 0 else "extends remaining life"}
            for r in ex.itertuples()]


def engine_status(st: DayState) -> dict[str, dict]:
    """Her motor için gün sonu konumu: takılı / bakımda / arızalı / yedek / overhaul."""
    sim = st.sim
    out: dict[str, dict] = {}
    for ac, engines in sim.installed.items():
        for pos, e in enumerate(engines, 1):
            status = ("failed" if e in sim.failed else "in_maintenance" if sim.in_maint[ac] else "installed")
            out[e] = {"status": status, "aircraft_id": ac, "position": pos, "base_id": sim.base_of[ac]}
    for b, store in sim.spares.items():
        for e in store.items:
            out[e] = {"status": "spare", "aircraft_id": None, "position": None, "base_id": b}
    for e, (b, eta) in sim.overhaul_eta.items():
        out[e] = {"status": "in_overhaul", "aircraft_id": None, "position": None, "base_id": b,
                  "expected_return_day": round(eta, 1)}
    for e in fleet_data().engines:   # kit bekleyen ve henüz ETA'sı olmayanlar
        out.setdefault(e, {"status": "in_overhaul", "aircraft_id": None, "position": None,
                           "base_id": fleet_data().engines[e].base_id})
    return out


def engine_row(engine_id: str, info: dict, st: DayState) -> dict:
    """Liste ve detay ekranları için tek motorun özeti (sadece tahminler)."""
    kpi = config.load("kpi")["risk"]
    flown = st.sim.flown[engine_id]
    p = prediction_row(engine_id, flown)
    b = info["base_id"]
    days_left = float(p.rul_low) / rate(b)
    diag = diagnosis(p)
    installed = info["status"] in ("installed", "in_maintenance", "failed")
    mode = p.predicted_fault_mode
    return {
        "engine_id": engine_id, "serial": serials()[engine_id], **info, "flights_flown": flown,
        "rul_low": round(float(p.rul_low), 1), "rul_mid": round(float(p.rul_mid), 1),
        "rul_high": round(float(p.rul_high), 1), "days_left": round(days_left, 1),
        "days_mid": round(float(p.rul_mid) / rate(b), 1), "days_high": round(float(p.rul_high) / rate(b), 1),
        "hours_per_flight": hours_per_flight(b),
        "risk": risk_class(days_left, kpi["critical_days"], kpi["warning_days"]) if installed else None,
        "diagnosis": diag,
        "parts_risk_kits": parts_risk(mode, days_left, st) if installed and diag["predicted_mode"] else [],
        # ekranlarda tek plan: bugünkü durumdan hesaplanan önerilen plan (plan ekranıyla aynı)
        "planned_removal_day": snapshot_plans(st)["optimized"].get(engine_id),
    }


def snapshot_plans(st: DayState) -> dict[str, dict[str, int]]:
    """Aynı durumda iki politikanın bugünkü planı (karşılaştırma için). Gün başına bir kez hesaplanır."""
    return _plans(st.day)


@lru_cache(maxsize=32)
def _plans(day: int) -> dict[str, dict[str, int]]:
    snap = day_state(day).sim.snapshot(day + 1)
    return {"optimized": recommended_policy().plan(snap), "rule_based": RuleBasedPolicy().plan(snap)}


def views(st: DayState) -> list[EngineView]:
    return st.sim.engine_views()
