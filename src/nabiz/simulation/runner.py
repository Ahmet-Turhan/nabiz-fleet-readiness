"""Simülasyonu config'den kurup tekrarlarla çalıştırır (ortak rastgele sayılar)."""
from __future__ import annotations

import pandas as pd

from nabiz import config
from nabiz.optimization.policy import Policy
from nabiz.simulation.data import FleetData, from_fleet_config
from nabiz.simulation.model import FleetSimulation, SimResult, SimSettings


def settings(sim_cfg: dict | None = None, kpi_cfg: dict | None = None) -> SimSettings:
    sim_cfg, kpi_cfg = sim_cfg or config.load("simulation"), kpi_cfg or config.load("kpi")
    r = sim_cfg["run"]
    return SimSettings(r["horizon_days"], r["plan_interval_days"], r["plan_horizon_days"],
                       sim_cfg["stochastic"]["lead_time_sigma"],
                       kpi_cfg["risk"]["critical_days"], kpi_cfg["risk"]["warning_days"])


def load_data(fleet_cfg: dict | None = None, lower_quantile: float | None = None, oracle: bool = False) -> FleetData:
    q = lower_quantile if lower_quantile is not None else config.load("kpi")["prediction"]["rul_lower_quantile"]
    return from_fleet_config(fleet_cfg or config.load("fleet"), q, oracle)


def run_one(data: FleetData, policy: Policy, seed: int, s: SimSettings | None = None) -> SimResult:
    return FleetSimulation(data, policy, s or settings(), seed).run()


def _summary(args) -> dict:
    data, p, sd, s = args
    return {"policy": p.name, "seed": sd, **run_one(data, p, sd, s).summary}


def run_replications(data: FleetData, policies: list[Policy], seeds: list[int],
                     s: SimSettings | None = None, executor=None) -> pd.DataFrame:
    """Her politika aynı seed listesiyle; satır = (politika, seed) KPI özeti.
    executor (ör. ProcessPoolExecutor) verilirse koşular paralel çalışır; her koşu kendi seed'iyle, sonuç seri ile aynı."""
    s = s or settings()
    jobs = [(data, p, sd, s) for p in policies for sd in seeds]
    if executor is None:
        return pd.DataFrame([_summary(j) for j in jobs])
    # uzun koşular (planlayan politikalar listede sonda) kuyruğa önce girsin; çıktı sırası korunur
    order = list(reversed(range(len(jobs))))
    out = dict(zip(order, executor.map(_summary, [jobs[i] for i in order])))
    return pd.DataFrame([out[i] for i in range(len(jobs))])


def _shock_job(args) -> dict:
    data, p, sd, s, shocks = args
    from nabiz.simulation.model import FleetSimulation
    r = FleetSimulation(data, p, s, sd, shocks).run()
    fleet = r.daily.groupby("day")[["ready", "assigned", "nmcm", "nmcs"]].sum()
    return {"seed": sd, **r.summary, "daily_mc": (fleet.ready / fleet.assigned).round(5).tolist(),
            "daily_nmcm": fleet.nmcm.tolist(), "daily_nmcs": fleet.nmcs.tolist()}


def run_with_shocks(data: FleetData, policy: Policy, seeds: list[int], shocks: tuple = (),
                    s: SimSettings | None = None, executor=None) -> list[dict]:
    """Tek politika, seed başına özet + günlük filo MC/NMCM/NMCS serisi (şok karşılaştırması, C3)."""
    jobs = [(data, policy, sd, s or settings(), tuple(shocks)) for sd in seeds]
    return [_shock_job(j) for j in jobs] if executor is None else list(executor.map(_shock_job, jobs))
