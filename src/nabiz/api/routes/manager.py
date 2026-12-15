"""Yönetici özeti uç noktası (Faz 7, C2): tek istekte bugün, son N gün, risk, aksiyon durumu ve yıllık görünüm."""
from __future__ import annotations

from fastapi import APIRouter

from nabiz import config
from nabiz.api import state as S
from nabiz.api.manager import outlook, window_stats
from nabiz.api.routes import fleet, scenarios, workorders
from nabiz.errors import NabizError

router = APIRouter(tags=["fleet"])


@router.get("/fleet/manager-summary")
def manager_summary(day: int = fleet.Day) -> dict:
    st = S.day_state(day)
    summ = fleet.fleet_summary(st.day)
    rows = fleet._rows(st)
    installed = [r for r in rows if r["risk"]]
    al = fleet.alerts(st.day)
    wo = workorders.list_work_orders(st.day, None)
    try:
        report = scenarios.plan_compare()["result"]
    except NabizError:                       # rapor senaryoları yüklenmemişse görünüm boş kalır
        report = None
    return {
        "day": st.day,
        "today": {**summ["fleet"], "bases": [{k: b[k] for k in ("base_id", "readiness", "required", "below_demand",
                                                                  "assigned", "ready")} for b in summ["bases"]]},
        "window": window_stats(st.result.daily, st.day, config.load("api")["manager"]["window_days"]),
        "risk": {"critical": sum(r["risk"] == "Critical" for r in installed),
                 "warning": sum(r["risk"] == "Warning" for r in installed),
                 "critical_unplanned": sum(r["risk"] == "Critical" and r["planned_removal_day"] is None for r in installed),
                 "parts_risk": sum(bool(r["parts_risk_kits"]) for r in installed)},
        "actions": {**wo["counts"], "overtaken": sum(w["overtaken"] for w in wo["work_orders"])},
        "alerts": {"total": al["total"], "top": al["alerts"][0]["code"] if al["alerts"] else None},
        "outlook": outlook(report),
        "notice": "Simulated fleet. MC rate counts engine-related causes only.",
    }
