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


def run_replications(data: FleetData, policies: list[Policy], seeds: list[int],
                     s: SimSettings | None = None) -> pd.DataFrame:
    """Her politika aynı seed listesiyle; satır = (politika, seed) KPI özeti."""
    s = s or settings()
    rows = [{"policy": p.name, "seed": sd, **run_one(data, p, sd, s).summary} for p in policies for sd in seeds]
    return pd.DataFrame(rows)
