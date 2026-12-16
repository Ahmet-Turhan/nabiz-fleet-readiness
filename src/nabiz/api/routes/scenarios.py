"""Senaryo endpoint'leri: parametreler, senaryo çalıştırma, kayıtlı senaryolar, stok yatırımı analizi."""
from __future__ import annotations

import json
import uuid
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import pandas as pd
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from nabiz import config
from nabiz.api.scenarios_service import KPIS, summarize
from nabiz.api.shocks_service import compare as compare_shock, validate as validate_shocks
from nabiz.db.connection import get_engine
from nabiz.errors import NabizError
from nabiz.optimization.cpsat import default_policy
from nabiz.optimization.policy import RuleBasedPolicy
from nabiz.simulation import runner, scenario
from nabiz.simulation.shocks import Shock

router = APIRouter(tags=["scenarios"])


class ScenarioRequest(BaseModel):
    name: str | None = Field(None, max_length=40, description="Optional label")
    overrides: dict[str, float] = Field(default_factory=dict,
                                        examples=[{"tempo_factor": 1.3}, {"modules.HPT.lead_time_days": 150}])
    save: bool = Field(True, description="false: compute only, nothing is written (used by the assistant, D-075)")


@lru_cache(maxsize=1)
def pool() -> ProcessPoolExecutor | None:
    """Senaryo koşuları için kalıcı süreç havuzu (her istekte süreç başlatma maliyeti olmasın). workers=1: seri."""
    n = config.load("api")["scenarios"]["workers"]
    return ProcessPoolExecutor(max_workers=n) if n > 1 else None


def _ui_seeds() -> list[int]:
    sim = config.load("simulation")
    return sim["run"]["seeds"][: sim["run"]["ui_replications"]]


def _run(overrides: dict) -> pd.DataFrame:
    cfg = scenario.apply(overrides)
    q = config.load("kpi")["prediction"]["rul_lower_quantile"]
    pols = [RuleBasedPolicy(), default_policy(cfg, config.load("simulation")["optimization"], q)]
    return runner.run_replications(runner.load_data(cfg, q), pols, _ui_seeds(), executor=pool())


@lru_cache(maxsize=1)
def baseline_runs() -> pd.DataFrame:
    return _run({})


class ShockItem(BaseModel):
    kind: Literal["supplier", "bay_loss", "surge"]
    start: int = Field(..., ge=0, description="First affected sim day")
    duration: int = Field(..., ge=1, description="Days")
    severity: float = Field(..., description="supplier/surge: factor; bay_loss: bays lost")
    base: str | None = Field(None, description="bay_loss: required; surge: empty = whole fleet; supplier: ignored")


class ShockRequest(BaseModel):
    shocks: list[ShockItem] = Field(..., examples=[[{"kind": "supplier", "start": 60, "duration": 90, "severity": 2.0}]])


def _recommended():
    cfg = config.load("fleet")
    q = config.load("kpi")["prediction"]["rul_lower_quantile"]
    return runner.load_data(cfg, q), default_policy(cfg, config.load("simulation")["optimization"], q)


@lru_cache(maxsize=1)
def baseline_series() -> tuple:
    """Normal koşulda önerilen politikanın günlük serileri (şok karşılaştırmasının ortak tabanı)."""
    data, pol = _recommended()
    return tuple(runner.run_with_shocks(data, pol, _ui_seeds(), (), executor=pool()))


@router.post("/scenarios/shock")
def run_shock(req: ShockRequest) -> dict:
    """Zaman pencereli şokları (tedarikçi, hangar kaybı, operasyon dalgası) önerilen politikayla çalıştırır;
    aynı seed'lerle normal senaryoyla günlük MC eğrisini karşılaştırır. Kaydedilmez."""
    lim = config.load("api")["shocks"]
    data, pol = _recommended()
    shocks = [Shock(x.kind, x.start, x.duration, x.severity, x.base if x.kind != "supplier" else None) for x in req.shocks]
    validate_shocks(shocks, {b: v.capacity for b, v in data.bases.items()}, runner.settings().horizon_days, lim)
    runs = runner.run_with_shocks(data, pol, _ui_seeds(), tuple(shocks), executor=pool())
    return {"shocks": [x.model_dump() for x in req.shocks], "policy": "optimized",
            **compare_shock(list(baseline_series()), runs, shocks, lim["recovery_tolerance"]),
            "note": "Recommended policy, same seeds with and without the shocks. Simulated fleet; not saved."}


@router.get("/scenarios/parameters")
def parameters() -> dict:
    """Senaryoda değiştirilebilen parametreler, varsayılanlar ve sınırlar."""
    fleet = config.load("fleet")
    pool = scenario._pool_per_class()
    per_ac = fleet["general"]["engines_per_aircraft"]
    params = [
        {"key": "tempo_factor", "label": "Flight tempo (all bases)", "default": 1.0, "min": 0.5, "max": 2.0, "step": 0.1, "unit": "×"},
        {"key": "lead_time_factor", "label": "Kit lead time (all kits)", "default": 1.0, "min": 0.5, "max": 3.0, "step": 0.1, "unit": "×"},
        {"key": "kit_service_level", "label": "Kit stock service level", "default": 0.90, "min": 0.5, "max": 0.99, "step": 0.01, "unit": ""},
    ]
    for b in fleet["bases"]:
        params += [
            {"key": f"bases.{b['id']}.aircraft", "label": f"{b['name']}: aircraft", "default": b["aircraft"],
             "min": 1, "max": pool[b["flight_class"]] // per_ac, "step": 1, "unit": ""},
            {"key": f"bases.{b['id']}.sorties_per_week", "label": f"{b['name']}: sorties per aircraft per week",
             "default": b["sorties_per_week"], "min": 0.5, "max": 7.0, "step": 0.5, "unit": ""},
            {"key": f"bases.{b['id']}.engine_change_bays", "label": f"{b['name']}: engine-change bays",
             "default": b["engine_change_bays"], "min": 1, "max": 6, "step": 1, "unit": ""},
            {"key": f"bases.{b['id']}.technician_teams", "label": f"{b['name']}: technician teams",
             "default": b["technician_teams"], "min": 1, "max": 6, "step": 1, "unit": ""},
            {"key": f"bases.{b['id']}.spare_engines", "label": f"{b['name']}: spare engines",
             "default": scenario.spares_available(b, pool, per_ac), "min": 0,
             "max": scenario.spares_available(b, pool, per_ac), "step": 1, "unit": ""},
            {"key": f"bases.{b['id']}.required_ready_fraction", "label": f"{b['name']}: required readiness",
             "default": b["required_ready_fraction"], "min": 0.5, "max": 1.0, "step": 0.05, "unit": ""},
        ]
    for k, v in fleet["modules"].items():
        params.append({"key": f"modules.{k}.lead_time_days", "label": f"{k} kit lead time", "default": v["lead_time_days"],
                       "min": 5, "max": 240, "step": 5, "unit": "days"})
    for k in ("scheduled_engine_change_days", "unscheduled_engine_change_days", "depot_overhaul_days"):
        d = fleet["maintenance"][k]
        params.append({"key": f"maintenance.{k}", "label": k.replace("_", " "), "default": d,
                       "min": 0.5, "max": max(d * 4, 10), "step": 0.5, "unit": "days"})
    lim = config.load("api")["shocks"]
    caps = {b: v.capacity for b, v in runner.load_data().bases.items()}
    return {"parameters": params, "replications": len(_ui_seeds()),
            "shocks": {"max_shocks": lim["max_shocks"], "horizon_days": runner.settings().horizon_days,
                       "supplier": [lim["supplier_min"], lim["supplier_max"]], "surge": [lim["surge_min"], lim["surge_max"]],
                       "bays": caps},
            "note": "Both policies run on the same seeds (common random numbers)."}


@router.post("/scenarios")
def run_scenario(req: ScenarioRequest) -> dict:
    """Senaryoyu iki politikayla, aynı seed'lerle çalıştırır; sonucu kaydeder (save=false ise kaydetmez) ve baz
    senaryoyla karşılaştırır."""
    runs = _run(req.overrides)        # geçersiz senaryo: ScenarioError -> 400 (main.py)
    sid, name = None, None
    if req.save:
        sid, name = _save(req, runs)
    base = summarize(baseline_runs())
    res = summarize(runs)
    rec = "optimized"
    vs_base = {k: res["policies"][rec][k]["mean"] - base["policies"][rec][k]["mean"]
               for k in res["policies"][rec] if k in base["policies"][rec]}
    return {"scenario_id": sid, "name": name, "overrides": req.overrides, "saved": req.save, "result": res,
            "baseline": base, "recommended_minus_baseline": vs_base}


def _save(req: ScenarioRequest, runs: pd.DataFrame) -> tuple[int, str]:
    name = f"{(req.name or 'user').strip()[:40]}-{uuid.uuid4().hex[:6]}"
    q = config.load("kpi")["prediction"]["rul_lower_quantile"]
    with get_engine().begin() as c:
        sid = c.execute(text("INSERT INTO dbo.scenario (name, params_json, lower_quantile) OUTPUT INSERTED.scenario_id "
                             "VALUES (:n, :p, :q)"), {"n": name, "p": json.dumps(req.overrides), "q": q}).scalar()
        runs.assign(scenario_id=sid, has_detail=False)[["scenario_id", "policy", "seed", "has_detail"] + KPIS
                                                       + ["kit_zero_stock_days"]].to_sql(
            "scenario_run", c, schema="dbo", if_exists="append", index=False)
    return sid, name


def _from_db(where: str, params: dict) -> pd.DataFrame:
    with get_engine().connect() as c:
        return pd.read_sql(text("SELECT s.scenario_id, s.name, s.params_json, r.policy, r.seed, "
                                + ", ".join(f"r.{k}" for k in KPIS) +
                                " FROM dbo.scenario s JOIN dbo.scenario_run r ON r.scenario_id = s.scenario_id "
                                + where), c, params=params)


@router.get("/scenarios")
def list_scenarios() -> dict:
    with get_engine().connect() as c:
        df = pd.read_sql("SELECT s.scenario_id, s.name, s.params_json, s.created_at, COUNT(r.run_id) AS runs "
                         "FROM dbo.scenario s LEFT JOIN dbo.scenario_run r ON r.scenario_id = s.scenario_id "
                         "GROUP BY s.scenario_id, s.name, s.params_json, s.created_at ORDER BY s.scenario_id", c)
    return {"scenarios": [{"scenario_id": int(r.scenario_id), "name": r.name, "overrides": json.loads(r.params_json),
                           "created_at": str(r.created_at), "runs": int(r.runs)} for r in df.itertuples()]}


@router.get("/scenarios/compare")
def compare_scenarios(ids: list[int] = Query(..., description="2 to 4 saved scenario ids")) -> dict:
    """Kayıtlı 2-4 senaryonun yan yana özeti (her iki politika; aynı KPI tanımları)."""
    lim = config.load("api")["scenarios"]
    ids = list(dict.fromkeys(ids))
    if not lim["compare_min"] <= len(ids) <= lim["compare_max"]:
        raise NabizError("scenario.compare_count", status=400, min=lim["compare_min"], max=lim["compare_max"])
    df = _from_db("WHERE s.scenario_id IN (" + ", ".join(f":i{n}" for n in range(len(ids))) + ")",
                  {f"i{n}": i for n, i in enumerate(ids)})
    missing = [i for i in ids if i not in set(df.scenario_id)]
    if missing:
        raise NabizError("scenario.not_found", status=404)
    out = []
    for i in ids:
        g = df[df.scenario_id == i]
        out.append({"scenario_id": i, "name": g.name.iloc[0], "overrides": json.loads(g.params_json.iloc[0]),
                    "result": summarize(g[g.policy.isin(["rule_based", "optimized"])])})
    return {"scenarios": out}


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int) -> dict:
    df = _from_db("WHERE s.scenario_id = :i", {"i": scenario_id})
    if df.empty:
        raise NabizError("scenario.not_found", status=404)
    return {"scenario_id": scenario_id, "name": df.name.iloc[0], "overrides": json.loads(df.params_json.iloc[0]),
            "result": summarize(df[df.policy.isin(["rule_based", "optimized"])])}


@router.get("/plan/compare", tags=["plan"])
def plan_compare() -> dict:
    """Önerilen ve kural tabanlı politikanın yıllık karşılaştırması (rapor, normal koşul, 30 seed)."""
    df = _from_db("WHERE s.name = :n", {"n": "baseline"})
    if df.empty:
        raise NabizError("scenario.reports_missing", status=404)
    return {"scenario": "baseline", "result": summarize(df[df.policy.isin(["rule_based", "optimized"])]),
            "note": "Recommended = CP-SAT schedule + predictive kit ordering. See docs/simulation_report.md."}


@router.get("/analysis/stock-investment")
def stock_investment(lead_time_factor: float = 1.0) -> dict:
    """Hizmet seviyesine göre kit stok yatırımı ve hazırlık (rapor koşuları, 30 seed)."""
    df = pd.read_csv(config.path("artifacts/service_level_results.csv"))
    df = df[df.lead_time_factor == lead_time_factor]
    if df.empty:
        raise NabizError("analysis.no_results", status=404, available="1.0, 2.0")
    stock_cols = [c for c in df.columns if c.startswith("stock_") and c != "stock_investment_mean"]
    rows = []
    for (sl, pol), g in df.groupby(["service_level", "policy"]):
        rows.append({"service_level": float(sl), "policy": pol, "stock_investment": float(g.base_stock_value.iloc[0]),
                     "stock": {c[6:]: int(g[c].iloc[0]) for c in stock_cols},
                     **{k: float(g[k].mean()) for k in ("readiness_mean", "unscheduled_removals", "kit_wait_mean",
                                                         "total_cost", "stock_investment_mean")}})
    return {"lead_time_factor": lead_time_factor, "rows": rows,
            "note": "Stock investment = base-stock value (Σ stock × kit cost), shown next to cost, not added to it."}
