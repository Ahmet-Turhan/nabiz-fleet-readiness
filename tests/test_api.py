"""Faz 4a API testleri: sözleşme, gerçek değer sızıntısı yok, zaman kontrolü tutarlı."""
import sys
import warnings
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

warnings.filterwarnings("ignore", category=DeprecationWarning)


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
pytestmark = pytest.mark.skipif(C is None, reason="database with Phase 2-3 data not available")
BANNED = {"true_fault_mode", "total_flights", "true_remaining_flights", "hs", "rul", "degradation_onset_flight"}
GETS = ["/health", "/meta", "/fleet/summary?day=0", "/fleet/summary?day=40", "/engines?day=0",
        "/engines?day=10&base=TRN&risk=Critical", "/engines?day=0&include_uninstalled=true", "/plan?day=0",
        "/plan?day=21&policy=rule_based", "/parts?day=60", "/scenarios/parameters", "/scenarios", "/plan/compare",
        "/analysis/stock-investment", "/analysis/stock-investment?lead_time_factor=2.0"]


def _keys(obj, out=None):
    out = set() if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


@pytest.mark.parametrize("url", GETS)
def test_endpoint_ok_and_no_ground_truth(url):
    r = C.get(url)
    assert r.status_code == 200, r.text
    assert not _keys(r.json()) & BANNED


def test_engine_detail_and_404():
    eid = C.get("/engines?day=0").json()["engines"][0]["engine_id"]
    d = C.get(f"/engines/{eid}?day=0").json()
    assert d["rul_low"] <= d["rul_mid"] <= d["rul_high"]
    assert len(d["rul_history"]) == max(d["flights_flown"], 1)
    assert not _keys(d) & BANNED
    assert C.get("/engines/NOPE?day=0").status_code == 404


def test_flight_hours_follow_the_base_flight_class():
    # FH dönüşümü config/fleet.toml'daki hours_per_sortie değerinden gelir (uçuş sınıfı aralığının ortası)
    from nabiz import config
    hours = {b["id"]: b["hours_per_sortie"] for b in config.load("fleet")["bases"]}
    for e in C.get("/engines?day=0").json()["engines"][:12]:
        d = C.get(f"/engines/{e['engine_id']}?day=0").json()
        assert d["hours_per_flight"] == hours[d["base_id"]]


def test_day_validation_and_clamp():
    assert C.get("/fleet/summary?day=-1").status_code == 422
    assert C.get("/fleet/summary?day=9999").json()["day"] == 365


def test_risk_sorted_and_counts_consistent():
    e = C.get("/engines?day=0").json()["engines"]
    order = {"Critical": 0, "Warning": 1, "Normal": 2}
    assert [order[x["risk"]] for x in e] == sorted(order[x["risk"]] for x in e)
    s = C.get("/fleet/summary?day=0").json()
    assert sum(b["critical"] for b in s["bases"]) == sum(x["risk"] == "Critical" for x in e)
    assert s["fleet"]["assigned"] == 34


def test_time_control_matches_stored_report_run():
    """Zaman kontrolü, veritabanındaki baseline/optimized/seed 101 koşusuyla aynı hazırlık eğrisini vermeli."""
    from nabiz.db.connection import get_engine
    trend = pd.DataFrame(C.get("/fleet/summary?day=60").json()["readiness_trend"])
    with get_engine().connect() as c:
        db = pd.read_sql("SELECT k.[day], SUM(k.ready) * 1.0 / SUM(k.assigned) AS readiness FROM dbo.kpi_daily k "
                         "JOIN dbo.scenario_run r ON r.run_id = k.run_id JOIN dbo.scenario s ON s.scenario_id = r.scenario_id "
                         "WHERE s.name = 'baseline' AND r.policy = 'optimized' AND r.seed = 101 AND k.[day] <= 60 "
                         "GROUP BY k.[day] ORDER BY k.[day]", c)
    assert len(trend) == 61
    assert (trend.readiness - db.readiness.round(3)).abs().max() < 1e-9


def test_plan_respects_capacity():
    p = C.get("/plan?day=0").json()
    for b in p["capacity_load"].values():
        assert max(b["daily_used"]) <= b["capacity"]


def test_invalid_scenario_rejected():
    assert C.post("/scenarios", json={"overrides": {"general.seed": 3}}).status_code == 400
    assert C.post("/scenarios", json={"overrides": {"bases.TRN.aircraft": 99}}).status_code == 400


def test_scenario_run_saved_and_cleaned_up():
    from nabiz.db.connection import get_engine
    r = C.post("/scenarios", json={"name": "pytest", "overrides": {"tempo_factor": 1.2}})
    assert r.status_code == 200, r.text
    body = r.json()
    sid = body["scenario_id"]
    try:
        assert body["result"]["replications"] == 10
        assert set(body["result"]["policies"]) == {"rule_based", "optimized"}
        assert body["recommended_minus_baseline"]["removals"] > 0       # daha yüksek tempo -> daha çok söküm
        got = C.get(f"/scenarios/{sid}").json()
        assert got["result"]["policies"]["optimized"]["total_cost"]["mean"] == pytest.approx(
            body["result"]["policies"]["optimized"]["total_cost"]["mean"], rel=1e-5)
    finally:
        with get_engine().begin() as c:
            c.exec_driver_sql("DELETE FROM dbo.scenario_run WHERE scenario_id = ?", (sid,))
            c.exec_driver_sql("DELETE FROM dbo.scenario WHERE scenario_id = ?", (sid,))


def test_stock_investment_kits_only():
    rows = C.get("/analysis/stock-investment").json()["rows"]
    assert set(rows[0]["stock"]) == {"fan", "LPC", "HPC", "HPT", "LPT"}


def test_planned_day_consistent_across_screens():
    plan = {r["engine_id"]: r["planned_day"] for r in C.get("/plan?day=7").json()["removals"]}
    for e in C.get("/engines?day=7").json()["engines"]:
        assert e["planned_removal_day"] == plan.get(e["engine_id"])


def test_serial_numbers_are_the_visible_identity():
    """D-061: her motorun benzersiz kurgusal seri numarası var; detay seri numarasıyla açılır, kaynak orada kalır."""
    import re
    rows = C.get("/engines?day=0&include_uninstalled=true").json()["engines"]
    serials = [r["serial"] for r in rows]
    assert len(serials) == len(set(serials)) and all(re.fullmatch(r"ESN-\d{5}", s) for s in serials)
    d = C.get(f"/engines/{rows[0]['serial']}?day=0").json()
    assert d["engine_id"] == rows[0]["engine_id"] and d["source"]["subset"] and d["source"]["unit"]
    assert C.get(f"/engines/{rows[0]['engine_id']}?day=0").status_code == 200     # iç anahtar da çalışır
    assert C.get("/engines/ESN-00000?day=0").status_code == 404
    plan = C.get("/plan?day=7").json()["removals"]
    assert all(re.fullmatch(r"ESN-\d{5}", r["serial"]) for r in plan)
    reasons = [x for r in rows for x in r["top_reasons"]]
    assert reasons and all(x["label_parts"]["kind"] in ("sensor", "plain") for x in reasons)


def test_errors_are_coded_for_translation():
    """D-063: hata yanıtı İngilizce detail + arayüzün çevirdiği code ve params taşır."""
    from nabiz.errors import MESSAGES
    cases = [
        (C.get("/engines/ESN-00000?day=0"), 404, "engine.unknown", {"engine": "ESN-00000"}),
        (C.post("/scenarios", json={"overrides": {"tempo_factor": 0}}), 400, "scenario.not_positive", {"param": "tempo_factor"}),
        (C.post("/scenarios", json={"overrides": {"bases.TRN.aircraft": 99}}), 400, "fleet.capacity", None),
        (C.get("/engines?day=abc"), 422, "request.invalid", {"field": "day"}),
        (C.get("/analysis/stock-investment?lead_time_factor=7"), 404, "analysis.no_results", None),
    ]
    for r, status, code, params in cases:
        body = r.json()
        assert r.status_code == status and body["code"] == code and body["code"] in MESSAGES, body
        assert isinstance(body["detail"], str) and body["detail"]
        if params is not None:
            assert body["params"] == params


def test_alerts_are_capped_sorted_and_link_to_screens():
    import tomllib
    cap = tomllib.loads(Path(__file__).resolve().parents[1].joinpath("config/api.toml").read_text(encoding="utf-8"))["alerts"]["max_shown"]
    for day in (0, 77, 200):
        r = C.get(f"/alerts?day={day}").json()
        assert len(r["alerts"]) <= cap and r["total"] >= len(r["alerts"])
        sev = [a["severity"] for a in r["alerts"]]
        assert sev == sorted(sev)
        for a in r["alerts"]:
            assert a["link"] in ("/", "/plan", "/parts") or a["link"].startswith("/engines/ESN-")


def test_alert_accuracy_endpoint():
    r = C.get("/model/alert-accuracy").json()
    assert r["engines"] == 90 and r["flights"] > 1000
    for lv in r["levels"].values():
        assert 0 <= lv["recall"] <= 1 and 0 <= lv["precision"] <= 1
    assert 0 <= r["late_miss_rate"] <= 1
    lt = r["lead_time"]
    assert lt["engines_flagged"] + lt["engines_missed"] == r["engines"] and lt["mean_flights"] > 0
    assert r["early_alarms"]["limit_days"] == 14 and r["early_alarms"]["per_1000_flights"] >= 0


def test_compare_saved_scenarios_and_limits():
    r = C.get("/scenarios/compare?ids=1&ids=2")
    assert r.status_code == 200
    sc = r.json()["scenarios"]
    assert [s["scenario_id"] for s in sc] == [1, 2]
    mc = sc[0]["result"]["policies"]["optimized"]["readiness_mean"]
    assert mc["p5"] <= mc["p10"] <= mc["mean"] + 1e-9 <= mc["p95"] + 1e-9
    assert C.get("/scenarios/compare?ids=1").json()["code"] == "scenario.compare_count"
    assert C.get("/scenarios/compare?ids=1&ids=2&ids=3&ids=4&ids=5").status_code == 400
    assert C.get("/scenarios/compare?ids=1&ids=99999").status_code == 404


def test_spare_engine_parameter_offered_per_base():
    ps = {p["key"]: p for p in C.get("/scenarios/parameters").json()["parameters"]}
    for b, n in (("TRN", 6), ("AIR", 8), ("PAT", 8)):
        p = ps[f"bases.{b}.spare_engines"]
        assert p["default"] == p["max"] == n and p["min"] == 0
    r = C.post("/scenarios", json={"overrides": {"bases.AIR.spare_engines": 9}})
    assert r.status_code == 400 and r.json()["code"] == "scenario.spares_range"
