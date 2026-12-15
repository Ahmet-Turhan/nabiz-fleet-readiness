"""Yönetici özeti hesapları (Faz 7, C2): yalnızca mevcut gün-N ve rapor verisinden türetilir."""
from __future__ import annotations

import pandas as pd


def window_stats(daily: pd.DataFrame, day: int, window: int) -> dict:
    """Son `window` gün (bugün dahil): filo MC ortalaması, talebin altında kalan üs-gün, NMCM/NMCS uçak-gün.
    daily: gün x üs satırları (day, base_id, assigned, ready, below_demand, nmcm, nmcs)."""
    start = max(0, day - window + 1)
    w = daily[(daily.day >= start) & (daily.day <= day)]
    fleet = w.groupby("day")[["ready", "assigned"]].sum()
    return {"from_day": start, "to_day": day, "days": int(len(fleet)),
            "mc_mean": round(float((fleet.ready / fleet.assigned).mean()), 4),
            "base_days_below": int(w.below_demand.sum()),
            "nmcm_days": int(w.nmcm.sum()), "nmcs_days": int(w.nmcs.sum())}


def outlook(report: dict | None) -> dict | None:
    """Rapor senaryosundan (normal koşul, 30 simülasyon yılı) önerilen politikanın yıllık görünümü."""
    if not report:
        return None
    opt, rule = report["policies"]["optimized"], report["policies"]["rule_based"]
    diff = report.get("optimized_minus_rule_based", {})
    cost = diff.get("total_cost", {})
    return {"replications": report["replications"],
            "mc_mean": round(opt["readiness_mean"]["mean"], 4), "mc_p10": round(opt["readiness_mean"]["p10"], 4),
            "rule_mc_mean": round(rule["readiness_mean"]["mean"], 4),
            "unscheduled_rate": round(opt["unscheduled_rate"]["mean"], 4),
            "rule_unscheduled_rate": round(rule["unscheduled_rate"]["mean"], 4),
            "cost_change": round(cost["mean"] / rule["total_cost"]["mean"], 4) if cost and rule["total_cost"]["mean"] else None}
