"""Optimize bakım politikası (OR-Tools CP-SAT), her üs için ayrı küçük model.

Her motor için ufuk içinde bir söküm günü (veya "bu ufukta değil") seçilir.
Kısıtlar: üssün günlük motor değişimi kapasitesi (devam eden işler dahil); yedek motor
(eldeki + overhaul'dan beklenen dönüşler); aynı uçağın iki motoru aynı gün başlamaz.
Amaç: beklenen maliyet = arıza riski x planlanmamış maliyet + (1 - risk) x (planlı maliyet + boşa giden ömür).
Arıza olasılığı: kalan ömür dağılımı tahmin aralığından kurulur (alt sınırda q, medyanda 0.5) ve
rastgele uçuş sayısıyla (Poisson) birleştirilir.
q nominal yüzdelik (0.10) değil, out-of-fold tahminlerde karar bölgesinde ölçülen gerçek aşılma oranıdır (D-045).
Sadece tahminleri kullanır; gerçek ömür görülmez.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from ortools.sat.python import cp_model

from nabiz.optimization.policy import EngineView, Plan, PlanningSnapshot

SCALE = 1000  # CP-SAT tamsayı çalışır: maliyetler 1/1000 birime yuvarlanır


@dataclass
class CostModel:
    scheduled: float              # planlı söküm + uçağın yerde kaldığı günler
    unscheduled: float            # planlanmamış söküm + daha uzun yerde kalma
    aircraft_down_per_day: float  # arızada yedek beklenirse eklenen yerde kalma maliyeti
    wasted_flight: float          # boşa giden bir uçuşluk ömrün maliyeti
    lower_quantile: float         # alt sınırın gerçek aşılma oranı (kalibre, D-045)


def rul_cdf(r: np.ndarray, rul_low: float, rul_mid: float, q: float) -> np.ndarray:
    """Kalan ömrün (uçuş) dağılımı: F(rul_low)=q, F(rul_mid)=0.5, uçlarda aynı eğimle doğrusal."""
    lo = max(rul_low, 1e-6)
    mid = max(rul_mid, lo + 1e-6)
    return np.clip(np.where(r <= lo, q * r / lo, q + (0.5 - q) * (r - lo) / (mid - lo)), 0.0, 1.0)


def failure_curve(e: EngineView, horizon: int, rate: float, q: float) -> np.ndarray:
    """t = 0..horizon gün içinde arıza olasılığı. Uçuş sayısı rastgele: N_t ~ Poisson(rate * t),
    P(arıza) = E[F_R(N_t)] (ömür, uçulan uçuş sayısına ulaşırsa arıza)."""
    n = np.arange(0, int(max(e.rul_mid, 1) * 4 + rate * horizon * 3 + 10))
    f_r = rul_cdf(n.astype(float), e.rul_low, e.rul_mid, q)
    out = np.empty(horizon + 1)
    for t in range(horizon + 1):
        lam = rate * t
        pmf = np.exp(n * np.log(lam) - lam - _log_factorial(n)) if lam > 0 else (n == 0).astype(float)
        out[t] = float(np.dot(pmf, f_r))
    return out


def _log_factorial(n: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, n.max() + 1)))])[n]


def removal_cost(f_d: float, e: EngineView, d: int, rate: float, c: CostModel, fail_cost: float) -> float:
    wasted = max(0.0, e.rul_mid - d * rate)                     # sökümde kalan beklenen ömür (uçuş)
    return f_d * fail_cost + (1 - f_d) * (c.scheduled + c.wasted_flight * wasted)


def skip_cost(f_h: float, c: CostModel, fail_cost: float) -> float:
    """Bu ufukta sökülmezse: ufuk içinde arıza riski, yoksa söküm daha sonra yine planlı olur."""
    return f_h * fail_cost + (1 - f_h) * c.scheduled


class CpSatPolicy:
    def __init__(self, costs: CostModel, rates: dict[str, float], time_limit_s: float = 2.0,
                 preorder_kits: bool = True):
        self.c, self.rates, self.time_limit_s = costs, rates, time_limit_s
        # Tahmine dayalı kit ön siparişi (teşhis -> lojistik, D-048)
        self.preorder_kits = preorder_kits
        self.name = "optimized" if preorder_kits else "optimized_no_preorder"
        self.last_status: dict[str, str] = {}

    def plan(self, s: PlanningSnapshot) -> Plan:
        plan: Plan = {}
        for base in s.capacity:
            cand = [e for e in s.engines if e.base_id == base and e.days_left <= s.horizon_days]
            if cand:
                plan.update(self._plan_base(s, base, cand))
        return plan

    def _plan_base(self, s: PlanningSnapshot, base: str, cand: list[EngineView]) -> Plan:
        m = cp_model.CpModel()
        h, cd, rate = s.horizon_days, s.change_days, self.rates[base]
        days = range(h - cd + 1)
        x = {(e.engine_id, d): m.new_bool_var(f"x_{e.engine_id}_{d}") for e in cand for d in days}
        skip = {e.engine_id: m.new_bool_var(f"skip_{e.engine_id}") for e in cand}
        # Aynı uçağın iki motoru aynı gün başlayamaz (simülasyon uçak başına günde bir değişim başlatır)
        by_ac: dict[str, list[EngineView]] = {}
        for e in cand:
            m.add_exactly_one([x[e.engine_id, d] for d in days] + [skip[e.engine_id]])
            by_ac.setdefault(e.aircraft_id, []).append(e)
        for ac_eng in by_ac.values():
            if len(ac_eng) > 1:
                for d in days:
                    m.add_at_most_one(x[e.engine_id, d] for e in ac_eng)
        # Kapasite: t gününde süren değişimler + zaten devam eden işler <= kapasite
        for t in range(h):
            active = [x[e.engine_id, d] for e in cand for d in days if d <= t < d + cd]
            if active:
                m.add(sum(active) + s.busy[base][t] <= s.capacity[base])
        # Yedek motor: t gününe kadar başlayan sökümler <= eldeki yedek + o güne kadar overhaul'dan dönecekler
        returns = s.spare_returns.get(base, [])
        for t in days:
            avail = s.spares[base] + sum(1 for r in returns if r <= t)
            started = [x[e.engine_id, d] for e in cand for d in days if d <= t]
            if len(started) > avail:
                m.add(sum(started) <= avail)
        # Arıza maliyeti: yedek yoksa uçak ilk overhaul dönüşüne kadar yerde bekler
        spare_wait = 0.0 if s.spares[base] > 0 else (min(returns) if returns else float(h))
        fail_cost = self.c.unscheduled + self.c.aircraft_down_per_day * spare_wait
        obj = []
        for e in cand:
            f = failure_curve(e, h, rate, self.c.lower_quantile)
            for d in days:
                obj.append(round(SCALE * removal_cost(f[d], e, d, rate, self.c, fail_cost)) * x[e.engine_id, d])
            obj.append(round(SCALE * skip_cost(f[h], self.c, fail_cost)) * skip[e.engine_id])
        m.minimize(sum(obj))
        solver = cp_model.CpSolver()
        # Tek iş parçacığı + deterministik süre: aynı girdi her zaman aynı planı verir
        solver.parameters.num_workers = 1
        solver.parameters.max_deterministic_time = self.time_limit_s
        solver.parameters.random_seed = 0
        status = solver.solve(m)
        self.last_status[base] = solver.status_name(status)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return {}
        return {e.engine_id: s.day + d for e in cand for d in days if solver.value(x[e.engine_id, d])}


def bound_exceedance(lower_quantile: float, mid_range: list[float]) -> float:
    """Out-of-fold tahminlerde, medyan kalan ömür mid_range içindeyken gerçek ömrün alt sınırın altında kalma oranı."""
    import pandas as pd

    from nabiz import config
    from nabiz.simulation.data import BOUND_COLUMNS

    o = pd.read_csv(config.path("artifacts/oof_predictions.csv"),
                    usecols=["rul", "rul_mid", BOUND_COLUMNS[lower_quantile]])
    z = o[(o.rul_mid > mid_range[0]) & (o.rul_mid <= mid_range[1])]
    return float((z.rul <= z[BOUND_COLUMNS[lower_quantile]]).mean())


def default_policy(fleet_cfg: dict, opt_cfg: dict, lower_quantile: float, preorder_kits: bool = True) -> CpSatPolicy:
    m, c = fleet_cfg["maintenance"], fleet_cfg["costs"]
    costs = CostModel(
        scheduled=c["scheduled_removal"] + c["aircraft_down_per_day"] * m["scheduled_engine_change_days"],
        unscheduled=c["unscheduled_removal"] + c["aircraft_down_per_day"] * m["unscheduled_engine_change_days"],
        aircraft_down_per_day=c["aircraft_down_per_day"],
        wasted_flight=opt_cfg["wasted_flight_cost"],
        lower_quantile=bound_exceedance(lower_quantile, opt_cfg["calibration_mid_range"]))
    rates = {b["id"]: b["sorties_per_week"] / 7 for b in fleet_cfg["bases"]}
    return CpSatPolicy(costs, rates, opt_cfg["time_limit_s"], preorder_kits)
