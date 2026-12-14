"""Uyarı isabeti (Faz 6, B3): risk sınıfları out-of-fold tahminlerde ne kadar doğru?

Tanımlar sonuçlar görülmeden sabitlendi (D-068):
- Tahmin sınıfı temkinli alt sınırdan (rul_low), gerçek sınıf gerçek kalan ömürden (rul) aynı eşiklerle:
  Kritik <= critical_days, Uyarı <= warning_days (gün = uçuş / üssün günlük uçuş temposu).
- Her uyarı düzeyi için: yakalama (recall), isabet (precision) ve geç kalma (gerçekte Kritik, tahmin Normal).
Her motor uçuşu bir gözlemdir; out-of-fold tahmin, motor eğitimde hiç görülmeden yapılmıştır.
"""
from __future__ import annotations

import pandas as pd

from nabiz import config


def day_rates() -> dict[str, float]:
    """Motor -> günlük uçuş (motorun filo üssünün temposu)."""
    from nabiz.simulation import runner
    data = runner.load_data()
    per_base = {b["id"]: b["sorties_per_week"] / 7 for b in config.load("fleet")["bases"]}
    return {e: per_base[v.base_id] for e, v in data.engines.items()}


def alert_accuracy(oof: pd.DataFrame, rates: dict[str, float], critical_days: float, warning_days: float) -> dict:
    d = oof[oof.engine_id.isin(rates)].copy()
    r = d.engine_id.map(rates)
    d["pred_days"], d["true_days"] = d.rul_low / r, d.rul / r

    def level(days: pd.Series, limit: float) -> pd.Series:
        return days <= limit

    out = {"engines": int(d.engine_id.nunique()), "flights": int(len(d)), "levels": {}}
    for name, limit in (("critical", critical_days), ("warning_or_worse", warning_days)):
        flag, truth = level(d.pred_days, limit), level(d.true_days, limit)
        tp = int((flag & truth).sum())
        out["levels"][name] = {
            "limit_days": limit, "flagged": int(flag.sum()), "truly_within": int(truth.sum()),
            "recall": tp / int(truth.sum()) if truth.any() else None,         # gerçekten yakın olanların kaçı işaretlendi
            "precision": tp / int(flag.sum()) if flag.any() else None,        # işaretlenenlerin kaçı gerçekten yakındı
        }
    crit_true = d.true_days <= critical_days
    out["late_miss_rate"] = float((crit_true & (d.pred_days > warning_days)).sum() / crit_true.sum()) if crit_true.any() else None
    # Kritik işaretlerin kaçı gerçekte en az Uyarı düzeyindeydi (30 gün içinde)?
    crit_flag = d.pred_days <= critical_days
    out["critical_flags_within_warning"] = float((crit_flag & (d.true_days <= warning_days)).sum() / crit_flag.sum()) if crit_flag.any() else None
    # İsabetsiz Kritik işaretler ne kadar erken? (gerçek kalan gün medyanı)
    early = d[(d.pred_days <= critical_days) & ~crit_true]
    out["early_flag_true_days_median"] = float(early.true_days.median()) if len(early) else None
    return out


def compute() -> dict:
    k = config.load("kpi")["risk"]
    oof = pd.read_csv(config.path("artifacts/oof_predictions.csv"), usecols=["engine_id", "cycle", "rul", "rul_low"])
    return alert_accuracy(oof, day_rates(), k["critical_days"], k["warning_days"])


if __name__ == "__main__":
    import json
    print(json.dumps(compute(), indent=2))
