"""Filo, motor, plan ve parça endpoint'leri (gün N durumu)."""
from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Query

from nabiz import config
from nabiz.api import state as S
from nabiz.api.alerts import build_alerts
from nabiz.ml.alert_accuracy import compute as alert_accuracy_compute
from nabiz.errors import NabizError
from nabiz.optimization.policy import change_days

router = APIRouter()
Day = Query(0, ge=0, description="Simulation day (0 = snapshot). Stateless: the API simulates day 0..N.")
RISK_ORDER = {"Critical": 0, "Warning": 1, "Normal": 2, None: 3}


def _rows(st: S.DayState) -> list[dict]:
    return [S.engine_row(e, info, st) for e, info in S.engine_status(st).items()]


@router.get("/fleet/summary", tags=["fleet"])
def fleet_summary(day: int = Day) -> dict:
    """Bugünkü hazırlık (üs ve filo), risk sayıları, kritik birikim ve hazırlık trendi."""
    st = S.day_state(day)
    daily = st.result.daily
    today = daily[daily.day == st.day]
    rows = _rows(st)
    bases = []
    for r in today.itertuples():
        b = S.static().base.set_index("base_id").loc[r.base_id]
        eng = [x for x in rows if x["base_id"] == r.base_id and x["risk"]]
        bases.append({"base_id": r.base_id, "name": b["name"], "assigned": int(r.assigned), "ready": int(r.ready),
                      "readiness": round(float(r.readiness), 3), "required": float(b.required_ready_fraction),
                      "below_demand": bool(r.below_demand), "in_maintenance": int(r.in_maintenance),
                      "nmcm": int(r.nmcm), "nmcs": int(r.nmcs),
                      "spares": len(st.sim.spares[r.base_id].items), "critical": sum(x["risk"] == "Critical" for x in eng),
                      "warning": sum(x["risk"] == "Warning" for x in eng),
                      "critical_backlog": int(r.critical_backlog),
                      "parts_risk": sum(bool(x["parts_risk_kits"]) for x in eng)})
    trend = daily.groupby("day")[["ready", "assigned"]].sum()
    return {
        "day": st.day, "horizon_days": S.horizon(),
        "fleet": {"assigned": int(today.assigned.sum()), "ready": int(today.ready.sum()),
                  "readiness": round(float(today.ready.sum() / today.assigned.sum()), 3),
                  "nmcm": int(today.nmcm.sum()), "nmcs": int(today.nmcs.sum())},
        "bases": bases,
        "readiness_trend": [{"day": int(d), "readiness": round(float(v.ready / v.assigned), 3)}
                            for d, v in trend.iterrows()],
        "notice": "Simulated fleet. Readiness counts engine-related causes only.",
    }


@router.get("/engines", tags=["engines"])
def engines(day: int = Day, base: str | None = None, risk: str | None = None,
            include_uninstalled: bool = False) -> dict:
    """Motor listesi: risk sınıfı (temkinli alt sınırdan), parça riski, plan, en etkili nedenler."""
    st = S.day_state(day)
    rows = [r for r in _rows(st) if (include_uninstalled or r["risk"]) and (not base or r["base_id"] == base)
            and (not risk or r["risk"] == risk)]
    for r in rows:
        r["top_reasons"] = S.top_reasons(r["engine_id"], r["flights_flown"]) if r["risk"] else []
    rows.sort(key=lambda r: (RISK_ORDER[r["risk"]], r["days_left"]))
    return {"day": st.day, "count": len(rows), "engines": rows}


@router.get("/engines/{engine}", tags=["engines"])
def engine_detail(engine: str, day: int = Day) -> dict:
    """Tek motor (seri numarası, ör. ESN-73412, veya engine_id): güven aralıklı kalan ömür geçmişi,
    sensör trendleri, SHAP nedenleri, arıza olasılıkları."""
    st = S.day_state(day)
    status = S.engine_status(st)
    engine_id = S.resolve_engine(engine)
    if engine_id not in status:
        raise NabizError("engine.unknown", status=404, engine=engine)
    row = S.engine_row(engine_id, status[engine_id], st)
    flown = max(st.sim.flown[engine_id], 1)
    pred = S.static().prediction.loc[engine_id].loc[:flown]
    trend = S.static().engine_flight.loc[engine_id].loc[:flown]
    eng = S.static().engine.set_index("engine_id").loc[engine_id]
    return {
        **row, "day": st.day,
        "source": {"subset": eng.source_subset, "unit": int(eng.source_unit), "flight_class": int(eng.flight_class)},
        "rul_history": [{"flight": int(f), "rul_low": round(float(p.rul_low), 1), "rul_mid": round(float(p.rul_mid), 1),
                         "rul_high": round(float(p.rul_high), 1)} for f, p in pred.iterrows()],
        "sensor_trends": {c: [round(float(v), 4) for v in trend[c]] for c in trend.columns},
        "reasons": S.top_reasons(engine_id, flown, n=5),
        "required_kits": S.kits_for(row["diagnosis"]["predicted_mode"]) if row["diagnosis"]["predicted_mode"] else [],
    }


@router.get("/plan", tags=["plan"])
def plan(day: int = Day, policy: str = Query("optimized", pattern="^(optimized|rule_based)$")) -> dict:
    """Bugünkü durumda 30 günlük söküm planı ve üs kapasite yükü (K5)."""
    st = S.day_state(day)
    plans = S.snapshot_plans(st)
    p = plans[policy]
    status = S.engine_status(st)
    dur = change_days(config.load("fleet")["maintenance"]["scheduled_engine_change_days"])
    items = []
    for e, d in sorted(p.items(), key=lambda x: x[1]):
        r = S.engine_row(e, status[e], st)
        items.append({"engine_id": e, "serial": r["serial"], "aircraft_id": r["aircraft_id"], "base_id": r["base_id"], "planned_day": d,
                      "days_left": r["days_left"], "risk": r["risk"], "predicted_mode": r["diagnosis"]["predicted_mode"],
                      "kits": S.kits_for(r["diagnosis"]["predicted_mode"]) if r["diagnosis"]["predicted_mode"] else [],
                      "parts_risk_kits": r["parts_risk_kits"],
                      "in_other_plan": e in plans["rule_based" if policy == "optimized" else "optimized"]})
    snap = st.sim.snapshot(st.day + 1)
    load = {}
    for b, cap in snap.capacity.items():
        planned = [0] * snap.horizon_days
        for it in items:
            if it["base_id"] == b:
                for k in range(dur):
                    i = it["planned_day"] - (st.day + 1) + k
                    if 0 <= i < snap.horizon_days:
                        planned[i] += 1
        used = [planned[i] + snap.busy[b][i] for i in range(snap.horizon_days)]
        load[b] = {"capacity": cap, "daily_used": used,
                   "load_7d": round(sum(used[:7]) / (cap * 7), 3), "load_30d": round(sum(used) / (cap * 30), 3)}
    return {"day": st.day, "policy": policy, "horizon_days": snap.horizon_days, "change_days": dur, "removals": items,
            "capacity_load": load,
            "note": "Plan computed for the current state; the simulation re-plans weekly."}


@router.get("/alerts", tags=["fleet"])
def alerts(day: int = Day) -> dict:
    """Öncelikli uyarılar: önem sırasına göre, aynı tür birleştirilmiş, her biri bir ekrana bağlı (B2)."""
    cfg = config.load("api")["alerts"]
    st = S.day_state(day)
    prev = _rows(S.day_state(st.day - 1)) if st.day > 0 else None
    load = {b: v["load_7d"] for b, v in plan(st.day, "optimized")["capacity_load"].items()}
    return {"day": st.day, **build_alerts(fleet_summary(st.day), _rows(st), prev, load, cfg["bay_load_7d"], cfg["max_shown"])}


@router.get("/model/alert-accuracy", tags=["fleet"])
@lru_cache(maxsize=1)
def alert_accuracy() -> dict:
    """Risk sınıflarının isabeti, out-of-fold tahminlerde ölçülür (B3, D-068). Zaman günüyle değişmez."""
    return {**alert_accuracy_compute(),
            "note": "Measured on out-of-fold predictions: every engine was predicted by a model that never saw it."}


@router.get("/parts", tags=["parts"])
def parts(day: int = Day) -> dict:
    """Kit stoğu, yoldaki siparişler, bekleyen overhaul'lar, stok geçmişi ve parça riski taşıyan motorlar."""
    st = S.day_state(day)
    sim = st.sim
    kits = S.static().module_kit.set_index("kit_id")
    hist = st.result.kits
    out = []
    for k, v in kits.iterrows():
        out.append({"kit_id": k, "on_hand": int(sim.kits[k].level), "in_transit": int(sim.kit_in_transit[k]),
                    "waiting_overhauls": len(sim.kits[k].get_queue), "base_stock": int(v.initial_stock),
                    "lead_time_days": int(v.lead_time_days), "kit_cost": float(v.kit_cost),
                    "history": hist[hist.kit_id == k].stock.astype(int).tolist()})
    status = S.engine_status(st)
    overhaul = [{"engine_id": e, "serial": S.serials()[e], "base_id": i["base_id"], "expected_return_day": i.get("expected_return_day")}
                for e, i in status.items() if i["status"] == "in_overhaul"]
    risky = [r for r in (S.engine_row(e, i, st) for e, i in status.items()) if r["parts_risk_kits"]]
    return {"day": st.day, "kits": out, "in_overhaul": sorted(overhaul, key=lambda x: x["expected_return_day"] or 1e9),
            "parts_risk_engines": [{"engine_id": r["engine_id"], "serial": r["serial"], "base_id": r["base_id"], "days_left": r["days_left"],
                                    "kits": r["parts_risk_kits"]} for r in risky]}
