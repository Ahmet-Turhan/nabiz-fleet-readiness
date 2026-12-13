"""Faz 3 raporu için senaryo koşuları (rapor seed'leri 101-130, D-047): python scripts/run_scenarios.py
Çıktılar: artifacts/scenario_results.csv, artifacts/service_level_results.csv
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.optimization.cpsat import default_policy  # noqa: E402
from nabiz.optimization.policy import RuleBasedPolicy  # noqa: E402
from nabiz.simulation import runner, scenario  # noqa: E402

t0 = time.time()
sim = config.load("simulation")
seeds = sim["run"]["seeds"][: sim["report"]["replications"]]
q = config.load("kpi")["prediction"]["rul_lower_quantile"]
q_alt = config.load("kpi")["prediction"]["alt_lower_quantile"]

SCENARIOS = {
    "baseline": ({}, q),
    "lead_time_x2": ({"lead_time_factor": 2.0}, q),
    "tempo_+30%": ({"tempo_factor": 1.3}, q),
    "one_bay_per_base": ({f"bases.{b}.engine_change_bays": 1 for b in ("TRN", "AIR", "PAT")}, q),
    "tempo_+30%_and_lead_time_x2": ({"tempo_factor": 1.3, "lead_time_factor": 2.0}, q),
    "bound_q05_baseline": ({}, q_alt),
    "bound_q05_tempo_+30%": ({"tempo_factor": 1.3}, q_alt),
    # Hangar/ekip darboğazı: değişim süreleri x3 (hangar motor dışı işlerle paylaşılır), tempo +%30
    "capacity_crunch": ({**{f"bases.{b}.engine_change_bays": 1 for b in ("TRN", "AIR", "PAT")},
                         "maintenance.scheduled_engine_change_days": 4.5,
                         "maintenance.unscheduled_engine_change_days": 12.0, "tempo_factor": 1.3}, q),
    "capacity_crunch_2bays": ({"maintenance.scheduled_engine_change_days": 4.5,
                               "maintenance.unscheduled_engine_change_days": 12.0, "tempo_factor": 1.3}, q),
}
# Sadece belirli senaryoları çalıştırıp mevcut sonuçlara eklemek için: --only ad1,ad2
ONLY = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--only=")), None)


def policies(cfg: dict, lq: float) -> list:
    oc = sim["optimization"]
    return [RuleBasedPolicy(), RuleBasedPolicy(preorder_kits=True),
            default_policy(cfg, oc, lq, preorder_kits=False), default_policy(cfg, oc, lq, preorder_kits=True)]


rows = []
for name, (ov, lq) in SCENARIOS.items():
    if ONLY and name not in ONLY:
        continue
    cfg = scenario.apply(ov)
    df = runner.run_replications(runner.load_data(cfg, lq), policies(cfg, lq), seeds)
    rows.append(df.assign(scenario=name, lower_quantile=lq))
    print(f"{name} done ({time.time() - t0:.0f}s)", flush=True)
out = config.path("artifacts")
res = pd.concat(rows)
if ONLY and (out / "scenario_results.csv").exists():
    old = pd.read_csv(out / "scenario_results.csv")
    res = pd.concat([old[~old.scenario.isin(ONLY)], res])
res.to_csv(out / "scenario_results.csv", index=False)
if ONLY:
    sys.exit(0)

# Stok yatırımı ve hazırlık: hizmet seviyesi taraması (normal tempo ve teslim süresi x2)
rows = []
for lt in (1.0, 2.0):
    for sl in sim["report"]["service_levels"]:
        cfg = scenario.apply({"kit_service_level": sl, "lead_time_factor": lt})
        pols = [RuleBasedPolicy(), default_policy(cfg, sim["optimization"], q, preorder_kits=True)]
        df = runner.run_replications(runner.load_data(cfg, q), pols, seeds)
        rows.append(df.assign(service_level=sl, lead_time_factor=lt, base_stock_value=scenario.stock_investment(cfg),
                              **{f"stock_{k}": v["initial_stock"] for k, v in cfg["modules"].items()}))
        print(f"service level {sl} lead x{lt} done ({time.time() - t0:.0f}s)", flush=True)
pd.concat(rows).to_csv(out / "service_level_results.csv", index=False)
print(f"total {time.time() - t0:.0f}s")
