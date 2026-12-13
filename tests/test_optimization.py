"""Faz 3b testleri: CP-SAT planı kısıtlara uyar, deterministiktir, risk eğrisi mantıklıdır."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz.optimization.cpsat import CostModel, CpSatPolicy, failure_curve, rul_cdf  # noqa: E402
from nabiz.optimization.policy import EngineView, PlanningSnapshot  # noqa: E402

COSTS = CostModel(scheduled=1.3, unscheduled=3.8, aircraft_down_per_day=0.2, wasted_flight=0.04, lower_quantile=0.06)


def snap(views, capacity=2, spares=10, busy=None, returns=None, horizon=30):
    return PlanningSnapshot(0, horizon, views, {"B": capacity}, {"B": busy or [0] * horizon}, {"B": spares},
                            {}, {}, {}, 2, 7, 30, {"B": returns or []})


def urgent(i, ac=None):
    return EngineView(f"e{i}", ac or f"A{i}", "B", 50, 0.5, 2.0, "HPT", 1.2)


def policy():
    return CpSatPolicy(COSTS, {"B": 3 / 7})


def test_failure_curve_increases_and_starts_at_zero():
    f = failure_curve(urgent(0), 30, 3 / 7, 0.06)
    assert f[0] == 0 and np.all(np.diff(f) >= -1e-12) and f[-1] <= 1


def test_rul_cdf_hits_quantiles():
    assert np.allclose(rul_cdf(np.array([4.0, 10.0]), 4.0, 10.0, 0.06), [0.06, 0.5])


def test_plan_respects_capacity():
    plan = policy().plan(snap([urgent(i) for i in range(6)], busy=[1] * 3 + [0] * 27))
    load = np.zeros(32)
    for d in plan.values():
        load[d:d + 2] += 1
    load[:3] += 1
    assert load.max() <= 2


def test_plan_respects_spares_and_returns():
    plan = policy().plan(snap([urgent(i) for i in range(5)], capacity=5, spares=1, returns=[10.0]))
    days = sorted(plan.values())
    assert sum(d <= 9 for d in days) <= 1 and len(days) <= 2


def test_two_engines_of_one_aircraft_not_same_day():
    plan = policy().plan(snap([urgent(1, "A1"), urgent(2, "A1")], capacity=5))
    assert len(set(plan.values())) == len(plan)


def test_healthy_engine_not_removed_and_deterministic():
    healthy = EngineView("h", "AH", "B", 5, 60, 80, "fan", 140.0)
    views = [urgent(i) for i in range(4)] + [healthy]
    a, b = policy().plan(snap(views)), policy().plan(snap(views))
    assert a == b and "h" not in a
