"""Yönetici özeti (Faz 7, C2): pencere hesapları (veritabanısız) ve uç nokta (veritabanıyla)."""
import sys
import warnings
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)

from nabiz.api.manager import outlook, window_stats  # noqa: E402


def _daily():
    rows = []
    for d in range(10):
        rows.append({"day": d, "base_id": "A", "assigned": 10, "ready": 10 if d < 8 else 7, "below_demand": d >= 8,
                     "nmcm": 0 if d < 8 else 2, "nmcs": 0 if d < 8 else 1})
        rows.append({"day": d, "base_id": "B", "assigned": 10, "ready": 10, "below_demand": False, "nmcm": 0, "nmcs": 0})
    return pd.DataFrame(rows)


def test_window_covers_the_last_days_including_today():
    w = window_stats(_daily(), day=9, window=3)
    assert (w["from_day"], w["to_day"], w["days"]) == (7, 9, 3)
    assert w["mc_mean"] == pytest.approx((1.0 + 0.85 + 0.85) / 3, abs=1e-4)
    assert (w["base_days_below"], w["nmcm_days"], w["nmcs_days"]) == (2, 4, 2)


def test_window_is_clipped_at_day_zero():
    w = window_stats(_daily(), day=1, window=30)
    assert (w["from_day"], w["days"], w["mc_mean"]) == (0, 2, 1.0)


def test_outlook_uses_the_recommended_policy_and_relative_cost():
    k = lambda m, p10=0.0: {"mean": m, "p10": p10}
    rep = {"replications": 30,
           "policies": {"optimized": {"readiness_mean": k(0.98, 0.97), "unscheduled_rate": k(0.05), "total_cost": k(95.0)},
                        "rule_based": {"readiness_mean": k(0.97), "unscheduled_rate": k(0.06), "total_cost": k(100.0)}},
           "optimized_minus_rule_based": {"total_cost": {"mean": -5.0, "ci95": 1.0}}}
    o = outlook(rep)
    assert (o["mc_mean"], o["mc_p10"], o["rule_mc_mean"], o["cost_change"]) == (0.98, 0.97, 0.97, -0.05)
    assert outlook(None) is None


def _client():
    try:
        from fastapi.testclient import TestClient

        from nabiz.api.main import app
        from nabiz.db.connection import get_engine
        with get_engine().connect() as c:
            if not c.exec_driver_sql("SELECT COUNT(*) FROM dbo.scenario_run").scalar():
                return None
        return TestClient(app)
    except Exception:
        return None


C = _client()


@pytest.mark.skipif(C is None, reason="database with Phase 2-3 data not available")
def test_manager_summary_matches_the_fleet_screens():
    m = C.get("/fleet/manager-summary?day=120").json()
    s = C.get("/fleet/summary?day=120").json()
    assert m["today"]["readiness"] == s["fleet"]["readiness"]
    assert {b["base_id"] for b in m["today"]["bases"]} == {b["base_id"] for b in s["bases"]}
    assert m["risk"]["critical"] == sum(b["critical"] for b in s["bases"])
    assert m["alerts"]["total"] == C.get("/alerts?day=120").json()["total"]
    assert m["window"]["to_day"] == 120 and 0 < m["window"]["mc_mean"] <= 1
    assert m["outlook"]["replications"] == 30 and m["outlook"]["mc_p10"] <= m["outlook"]["mc_mean"]
