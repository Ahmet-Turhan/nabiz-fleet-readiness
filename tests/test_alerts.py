"""Öncelikli uyarı kuralları (Faz 6, B2): veritabanı gerektirmez, saf fonksiyon."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz.api.alerts import build_alerts  # noqa: E402


def row(serial, risk="Normal", status="installed", planned=None, parts=(), engine_id=None):
    return {"engine_id": engine_id or serial, "serial": serial, "risk": risk, "status": status,
            "planned_removal_day": planned, "parts_risk_kits": list(parts)}


def summary(below=(), nmcs=0):
    bases = [{"base_id": b, "below_demand": b in below, "nmcs": nmcs if b == "AIR" else 0} for b in ("TRN", "AIR", "PAT")]
    return {"fleet": {"nmcs": nmcs}, "bases": bases}


def test_quiet_fleet_has_no_alerts():
    out = build_alerts(summary(), [row("E1"), row("E2", "Warning", planned=20)], None, {"TRN": 0.2}, 0.9, 5)
    assert out == {"total": 0, "alerts": []}


def test_same_kind_is_grouped_and_sorted_by_severity():
    rows = [row("E1", "Critical"), row("E2", "Critical"), row("E3", "Warning", parts=["HPT"]),
            row("E4", None, status="failed")]
    out = build_alerts(summary(below=["PAT"], nmcs=2), rows, None, {"TRN": 0.95, "AIR": 0.5}, 0.9, 10)
    codes = [a["code"] for a in out["alerts"]]
    assert codes[0] == "engine.failed"
    assert set(codes) == {"engine.failed", "engine.critical_unplanned", "base.below_demand", "parts.risk",
                          "supply.nmcs", "bay.overload"}
    crit = next(a for a in out["alerts"] if a["code"] == "engine.critical_unplanned")
    assert crit["count"] == 2 and crit["subjects"] == ["E1", "E2"] and crit["link"] == "/plan"
    assert next(a for a in out["alerts"] if a["code"] == "parts.risk")["link"] == "/engines/E3"
    assert next(a for a in out["alerts"] if a["code"] == "bay.overload")["subjects"] == ["TRN"]
    sev = [a["severity"] for a in out["alerts"]]
    assert sev == sorted(sev)


def test_planned_critical_engine_is_not_an_alert_and_cap_applies():
    rows = [row("E1", "Critical", planned=3), row("E2", "Critical", status="in_maintenance")]
    assert build_alerts(summary(), rows, None, {}, 0.9, 5)["total"] == 0
    many = [row(f"E{i}", "Critical") for i in range(3)] + [row("F", None, status="failed"), row("P", "Warning", parts=["x"])]
    out = build_alerts(summary(below=["TRN"], nmcs=1), many, None, {"AIR": 1.0}, 0.9, 2)
    assert out["total"] == 6 and len(out["alerts"]) == 2


def test_risk_class_rise_since_yesterday():
    prev = [row("E1", "Warning"), row("E2", "Critical"), row("E3", "Normal")]
    now = [row("E1", "Critical", planned=4), row("E2", "Critical", planned=2), row("E3", "Normal")]
    out = build_alerts(summary(), now, prev, {}, 0.9, 5)
    assert [(a["code"], a["subjects"]) for a in out["alerts"]] == [("engine.risk_up", ["E1"])]
