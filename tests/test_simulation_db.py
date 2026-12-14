"""Faz 3 veritabanı testleri: simülasyon tabloları rapor sonuçlarıyla tutarlı."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402


def _engine():
    try:
        from nabiz.db.connection import get_engine
        eng = get_engine()
        with eng.connect() as c:
            if not c.exec_driver_sql("SELECT COUNT(*) FROM dbo.scenario_run").scalar():
                return None
        return eng
    except Exception:
        return None


ENG = _engine()
pytestmark = pytest.mark.skipif(ENG is None, reason="simulation tables not loaded")


def q(sql: str) -> pd.DataFrame:
    with ENG.connect() as c:
        return pd.read_sql(sql, c)


def test_every_report_run_is_in_database():
    csv = pd.read_csv(config.path("artifacts/scenario_results.csv"))
    db = q("SELECT s.name AS scenario, r.policy, r.seed, r.total_cost FROM dbo.scenario_run r "
           "JOIN dbo.scenario s ON s.scenario_id = r.scenario_id")
    m = csv.merge(db, on=["scenario", "policy", "seed"], suffixes=("", "_db"))
    assert len(db) == len(csv) == len(m)
    assert (m.total_cost - m.total_cost_db).abs().max() < 1e-3


def test_detail_only_for_detail_policies_and_complete():
    d = q("SELECT r.policy, r.has_detail, COUNT(k.[day]) AS n FROM dbo.scenario_run r "
          "LEFT JOIN dbo.kpi_daily k ON k.run_id = r.run_id GROUP BY r.run_id, r.policy, r.has_detail")
    horizon = config.load("simulation")["run"]["horizon_days"] + 1
    assert set(d[d.has_detail].policy) == {"rule_based", "optimized"}
    assert (d[d.has_detail].n == horizon * 3).all() and (d[~d.has_detail].n == 0).all()


def test_summary_matches_daily_and_events():
    d = q("""SELECT TOP 20 r.run_id, r.readiness_mean, r.removals,
                (SELECT AVG(CAST(f.r AS FLOAT)) FROM (SELECT [day], SUM(ready) * 1.0 / SUM(assigned) AS r
                     FROM dbo.kpi_daily WHERE run_id = r.run_id GROUP BY [day]) f) AS readiness_daily,
                (SELECT COUNT(*) FROM dbo.maintenance_event e WHERE e.run_id = r.run_id
                     AND e.event_type IN ('scheduled_removal', 'unscheduled_removal')) AS removals_events
             FROM dbo.scenario_run r WHERE r.has_detail = 1 ORDER BY r.run_id""")
    assert ((d.readiness_mean - d.readiness_daily).abs() < 1e-5).all()
    assert (d.removals == d.removals_events).all()


def test_not_mission_capable_split_matches_down_days():
    """K11/K12: günlük NMCM + NMCS toplamı, koşu özetindeki uçak-gün kaybına eşit (detaylı koşular)."""
    d = q("SELECT r.run_id, r.aircraft_down_days, SUM(k.nmcm + k.nmcs) AS nmc, SUM(k.assigned - k.ready) AS down "
          "FROM dbo.scenario_run r JOIN dbo.kpi_daily k ON k.run_id = r.run_id GROUP BY r.run_id, r.aircraft_down_days")
    assert len(d) > 0
    assert (d.nmc == d.down).all()
    assert (d.nmc - d.aircraft_down_days).abs().max() < 1e-6
