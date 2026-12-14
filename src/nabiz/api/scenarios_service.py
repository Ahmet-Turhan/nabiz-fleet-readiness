"""Senaryo sonuçlarının özetlenmesi (rapor ve kullanıcı senaryoları için ortak)."""
from __future__ import annotations

import numpy as np
import pandas as pd

KPIS = ["readiness_mean", "shortfall_days", "removals", "unscheduled_removals", "unscheduled_rate",
        "wasted_life_mean", "aircraft_down_days", "total_cost", "kit_wait_mean", "stock_investment_mean"]
# Sadece canlı koşularda olan KPI'lar (scenario_run'da saklanmaz): uçak-gün NMCM / NMCS (K11, K12)
LIVE_KPIS = ["nmcm_days", "nmcs_days"]


# Student t, %97.5 kritik değerleri (df 1-30); scipy eklememek için tablo
_T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
         2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def t_crit(df: int) -> float:
    return _T975[df - 1] if 1 <= df <= 30 else 1.96 + 2.4 / df


def summarize(runs: pd.DataFrame) -> dict:
    """runs: policy, seed, KPI sütunları. Politika başına ortalama ve %5-95; seed eşleştirmeli fark (optimized - rule)."""
    out: dict = {"replications": int(runs.seed.nunique()), "policies": {}}
    kpis = KPIS + [k for k in LIVE_KPIS if k in runs.columns]
    for pol, g in runs.groupby("policy"):
        # p10: "10 yılın 9'unda" cümlesi için (her tekrar bir simülasyon yılı)
        out["policies"][pol] = {k: {"mean": float(g[k].mean()), "p5": float(g[k].quantile(0.05)),
                                    "p10": float(g[k].quantile(0.10)), "p95": float(g[k].quantile(0.95))} for k in kpis}
    if {"optimized", "rule_based"} <= set(runs.policy):
        diff = {}
        for k in kpis:
            p = runs.pivot(index="seed", columns="policy", values=k)
            d = (p.optimized - p.rule_based).dropna()
            ci = float(t_crit(len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else None
            diff[k] = {"mean": float(d.mean()), "ci95": ci}
        out["optimized_minus_rule_based"] = diff
    return out
