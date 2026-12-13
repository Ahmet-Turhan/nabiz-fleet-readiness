"""Faz 3 simülasyon sonuçlarını SQL Server'a yükler (D-051).

- scenario_run: artifacts/scenario_results.csv içindeki tüm koşuların özetleri (4 politika)
- kpi_daily, maintenance_event, planned_removal, kit_inventory_daily: sadece rule_based ve optimized;
  bu koşular aynı seed'lerle yeniden çalıştırılır ve özetin CSV ile aynı olduğu doğrulanır (deterministik).
Kullanım: python scripts/load_simulation.py   (önce run_scenarios.py)
"""
import json
import math
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.db.connection import get_engine  # noqa: E402
from nabiz.db.load import apply_schema  # noqa: E402
from nabiz.simulation import runner, scenario  # noqa: E402
from nabiz.simulation.report import DETAIL_POLICIES, policies, report_scenarios  # noqa: E402

t0 = time.time()
kpi = config.load("kpi")["prediction"]
SCEN = report_scenarios(kpi["rul_lower_quantile"], kpi["alt_lower_quantile"])
SUMMARY_COLS = ["readiness_mean", "shortfall_days", "removals", "unscheduled_removals", "unscheduled_rate",
                "wasted_life_mean", "aircraft_down_days", "total_cost", "kit_zero_stock_days", "kit_wait_mean",
                "stock_investment_mean"]
EVENT_COLS = ["day", "end_day", "event_type", "base_id", "aircraft_id", "engine_id", "replacement_engine_id",
              "kit_id", "kit_wait_days", "flights_flown", "true_remaining_flights", "cost"]

summary = pd.read_csv(config.path("artifacts/scenario_results.csv"))
missing = set(SCEN) - set(summary.scenario)
if missing:
    sys.exit(f"run scripts/run_scenarios.py first, missing scenarios: {sorted(missing)}")

apply_schema(config.path("src/nabiz/db/schema_simulation.sql"))
eng = get_engine()
with eng.begin() as c:
    for name, (ov, lq) in SCEN.items():
        c.execute(text("INSERT INTO dbo.scenario (name, params_json, lower_quantile) VALUES (:n, :p, :q)"),
                  {"n": name, "p": json.dumps(ov), "q": lq})
    sid = dict(c.execute(text("SELECT name, scenario_id FROM dbo.scenario")).all())
    runs = summary[summary.scenario.isin(SCEN)].assign(
        scenario_id=lambda d: d.scenario.map(sid), has_detail=lambda d: d.policy.isin(DETAIL_POLICIES))
    runs[["scenario_id", "policy", "seed", "has_detail"] + SUMMARY_COLS].to_sql(
        "scenario_run", c, schema="dbo", if_exists="append", index=False, chunksize=2000)
    rid = {(s, p, sd): r for r, s, p, sd in
           c.execute(text("SELECT run_id, scenario_id, policy, seed FROM dbo.scenario_run")).all()}

counts = {"kpi_daily": 0, "maintenance_event": 0, "planned_removal": 0, "kit_inventory_daily": 0}
for name, (ov, lq) in SCEN.items():
    cfg = scenario.apply(ov)
    data = runner.load_data(cfg, lq)
    pols = [p for p in policies(cfg, lq) if p.name in DETAIL_POLICIES]
    parts = {k: [] for k in counts}
    for p in pols:
        for seed in sorted(runs[(runs.scenario == name) & (runs.policy == p.name)].seed):
            r = runner.run_one(data, p, int(seed))
            ref = runs[(runs.scenario == name) & (runs.policy == p.name) & (runs.seed == seed)].iloc[0]
            for k in SUMMARY_COLS:   # yeniden koşu, rapordaki özetle birebir aynı olmalı
                if not math.isclose(r.summary[k], ref[k], rel_tol=1e-9, abs_tol=1e-9):
                    sys.exit(f"mismatch {name}/{p.name}/{seed}/{k}: {r.summary[k]} vs {ref[k]}")
            run_id = rid[(sid[name], p.name, int(seed))]
            parts["kpi_daily"].append(r.daily.assign(run_id=run_id))
            ev = r.events.rename(columns={"event": "event_type"}).reindex(columns=EVENT_COLS)
            parts["maintenance_event"].append(ev.assign(run_id=run_id))
            parts["planned_removal"].append(r.plans.drop_duplicates(["plan_day", "engine_id"]).assign(run_id=run_id))
            parts["kit_inventory_daily"].append(r.kits.assign(run_id=run_id))
    with eng.begin() as c:
        for table, frames in parts.items():
            df = pd.concat(frames, ignore_index=True)
            df.to_sql(table, c, schema="dbo", if_exists="append", index=False, chunksize=5000)
            counts[table] += len(df)
    print(f"{name} loaded ({time.time() - t0:.0f}s)", flush=True)

print({"scenario": len(sid), "scenario_run": len(runs), **counts}, f"total {time.time() - t0:.0f}s")
