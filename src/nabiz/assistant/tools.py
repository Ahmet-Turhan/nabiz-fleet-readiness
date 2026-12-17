"""Asistanın araçları: mevcut API fonksiyonlarını süreç içinde çağırır ve modele KISA özet verir (D-075).
Hepsi salt okurdur. Simülasyon günü modelden değil, istekten (arayüzdeki gün) gelir; model günü değiştiremez.
Oranlar yüzde olarak, bir ondalıkla verilir (modelin dönüştürme hatası yapmaması için)."""
from __future__ import annotations

from typing import Any, Callable

from nabiz import config
from nabiz.errors import NabizError

BASES = {"TRN": "Training Base", "AIR": "Airlift Base", "PAT": "Patrol Base"}
REPORT_SCENARIOS = {
    "baseline": "normal conditions",
    "lead_time_x2": "kit lead time x2",
    "tempo_+30%": "flight tempo +30 %",
    "tempo_+30%_and_lead_time_x2": "tempo +30 % and kit lead time x2",
    "one_bay_per_base": "one engine-change bay per base",
    "capacity_crunch": "1 bay per base, slower engine changes, tempo +30 %",
    "capacity_crunch_2bays": "slower engine changes, tempo +30 %, normal bays",
    "bound_q05_baseline": "normal conditions, stricter 5 % bound for decisions",
    "bound_q05_tempo_+30%": "tempo +30 %, stricter 5 % bound for decisions",
}
ALERT_TEXT = {      # kodlar nabiz.api.alerts.SEVERITY ile aynı (testle denetlenir)
    "engine.failed": "engines failed and await an engine change",
    "base.below_demand": "bases below their demand",
    "engine.critical_unplanned": "Critical engines without a planned removal",
    "supply.nmcs": "aircraft waiting for a spare engine (NMCS)",
    "parts.risk": "engines near removal whose kit may not arrive in time (parts risk)",
    "bay.overload": "engine-change bays nearly full in the next 7 days",
    "engine.risk_up": "engines whose risk class went up since yesterday",
}


def pct(x: float | None) -> float | None:
    return None if x is None else round(100 * float(x), 1)


def r1(x: float | None) -> float | None:
    return None if x is None else round(float(x), 1)


def _limit() -> int:
    return config.load("api")["assistant"]["list_limit"]


def _base(b: str | None) -> str | None:
    if not b:
        return None
    b = b.strip().upper()
    for code, name in BASES.items():
        if b in (code, name.upper(), name.split()[0].upper()):
            return code
    raise NabizError("scenario.unknown_base", base=b)


def _engine_line(r: dict, reasons: int = 2) -> dict:
    d = r.get("diagnosis") or {}
    return {"esn": r["serial"], "aircraft": r.get("aircraft_id"), "base": r.get("base_id"), "status": r.get("status"),
            "risk": r.get("risk"),
            "days_left_conservative": r1(r.get("days_left")), "days_left_median": r1(r.get("days_mid")),
            "days_left_upper": r1(r.get("days_high")),
            "predicted_fault": d.get("predicted_mode") if d.get("status") == "diagnosed" else None,
            "fault_confidence_pct": pct(d.get("confidence")) if d.get("status") == "diagnosed" else None,
            "planned_removal_day": r.get("planned_removal_day"),
            "kits_at_parts_risk": r.get("parts_risk_kits") or [],
            "top_reasons": [t["label"] for t in (r.get("top_reasons") or r.get("reasons") or [])][:reasons]}


# ---------------------------------------------------------------- araç gövdeleri (day = istekten)
def get_fleet_status(day: int) -> dict:
    from nabiz.api.routes import fleet
    f = fleet.fleet_summary(day)
    return {"day": f["day"],
            "fleet": {"mc_rate_pct": pct(f["fleet"]["readiness"]), "aircraft_assigned": f["fleet"]["assigned"],
                      "aircraft_ready": f["fleet"]["ready"], "nmcm_aircraft": f["fleet"]["nmcm"],
                      "nmcs_aircraft": f["fleet"]["nmcs"]},
            "bases": [{"base": b["base_id"], "name": b["name"], "mc_rate_pct": pct(b["readiness"]),
                       "demand_pct": pct(b["required"]), "below_demand": b["below_demand"],
                       "aircraft_assigned": b["assigned"], "aircraft_ready": b["ready"],
                       "in_maintenance": b["in_maintenance"], "nmcm_aircraft": b["nmcm"], "nmcs_aircraft": b["nmcs"],
                       "spare_engines": b["spares"], "critical_engines": b["critical"], "warning_engines": b["warning"],
                       "critical_without_plan": b["critical_backlog"], "engines_at_parts_risk": b["parts_risk"]}
                      for b in f["bases"]]}


def list_engines(day: int, base: str | None = None, risk: str | None = None) -> dict:
    from nabiz.api.routes import fleet
    # model bazen "Critical,Warning" veya küçük harf gönderir: geçerli sınıflar ayıklanır, hiçbiri yoksa filtre yok
    want = {x.strip().capitalize() for x in (risk or "").replace("/", ",").split(",")} & {"Critical", "Warning", "Normal"}
    rows = fleet.engines(day, _base(base), None, False)["engines"]
    rows = [r for r in rows if r["risk"] in want] if want else \
        ([r for r in rows if r["risk"] in ("Critical", "Warning")] or rows)      # filtre yoksa önce riskliler
    risk = ",".join(sorted(want)) or None
    lim = _limit()
    return {"day": day, "filter": {"base": _base(base), "risk": risk}, "matching_engines": len(rows),
            "shown": min(len(rows), lim), "sorted_by": "conservative days left, most urgent first",
            "engines": [_engine_line(r) for r in rows[:lim]]}


def get_engine(day: int, esn: str) -> dict:
    from nabiz.api.routes import fleet
    e = fleet.engine_detail(esn.strip().upper(), day)
    d = e.get("diagnosis") or {}
    probs = sorted((d.get("probabilities") or {}).items(), key=lambda x: -x[1])[:3]
    return {"day": day, **_engine_line(e, reasons=5),
            "remaining_flights": {"conservative": r1(e.get("rul_low")), "median": r1(e.get("rul_mid")),
                                  "upper": r1(e.get("rul_high"))},
            "interval": "80 % prediction interval; decisions use the conservative (lower) bound",
            "fault_probabilities_pct": {k: pct(v) for k, v in probs} if d.get("status") == "diagnosed" else {},
            "diagnosis_status": d.get("status"), "required_kits": e.get("required_kits") or [],
            "data_source": e.get("source")}


def get_alerts(day: int) -> dict:
    from nabiz.api.routes import fleet
    a = fleet.alerts(day)
    return {"day": day, "total": a["total"],
            "alerts": [{"kind": x["code"], "meaning": ALERT_TEXT.get(x["code"], x["code"]), "severity_rank": x["severity"],
                        "count": x["count"], "subjects": x["subjects"]} for x in a["alerts"]]}


def get_maintenance_plan(day: int, policy: str = "optimized") -> dict:
    from nabiz.api.routes import fleet
    policy = "rule_based" if policy == "rule_based" else "optimized"
    p = fleet.plan(day, policy)
    return {"day": day, "policy": "recommended (optimized)" if policy == "optimized" else "rule-based",
            "horizon_days": p["horizon_days"],
            "removals": [{"esn": r["serial"], "aircraft": r["aircraft_id"], "base": r["base_id"],
                          "planned_day": r["planned_day"], "risk": r["risk"],
                          "days_left_conservative": r1(r["days_left"]), "kits": r["kits"],
                          "kits_at_parts_risk": r["parts_risk_kits"]} for r in p["removals"]],
            "bay_load_next_30_days_pct": {b: pct(v["load_30d"]) for b, v in p["capacity_load"].items()},
            "bays_per_base": {b: v["capacity"] for b, v in p["capacity_load"].items()}}


def get_parts(day: int) -> dict:
    from nabiz.api.routes import fleet
    p = fleet.parts(day)
    return {"day": day,
            "kits": [{"kit": k["kit_id"], "on_hand": k["on_hand"], "in_transit": k["in_transit"],
                      "overhauls_waiting": k["waiting_overhauls"], "target_stock": k["base_stock"],
                      "lead_time_days": k["lead_time_days"]} for k in p["kits"]],
            "engines_at_parts_risk": [{"esn": r["serial"], "base": r["base_id"], "kits": r["kits"],
                                       "days_left_conservative": r1(r["days_left"])} for r in p["parts_risk_engines"]],
            "engines_in_overhaul": len(p["in_overhaul"])}


def get_work_orders(day: int, status: str | None = None) -> dict:
    from nabiz.api.routes import workorders
    w = workorders.list_work_orders(day, status or None)
    lim = _limit()
    return {"day": day, "counts": w["counts"], "shown": min(len(w["work_orders"]), lim),
            "work_orders": [{"id": f"WO-{x['work_order_id']}", "esn": x.get("serial"), "base": x["base_id"],
                             "status": x["status"], "source": x["source"], "planned_day": x.get("planned_day"),
                             "assigned_bay": x.get("assigned_bay"), "assigned_day": x.get("assigned_day")}
                            for x in w["work_orders"][:lim]],
            "note": "Work orders are a decision record; they do not change the simulation."}


def get_manager_summary(day: int) -> dict:
    from nabiz.api.routes import manager
    m = manager.manager_summary(day)
    w, o = m["window"], m["outlook"] or {}
    return {"day": day,
            "last_days": {"from_day": w["from_day"], "to_day": w["to_day"], "mc_rate_pct": pct(w["mc_mean"]),
                          "base_days_below_demand": w["base_days_below"], "nmcm_aircraft_days": w["nmcm_days"],
                          "nmcs_aircraft_days": w["nmcs_days"]},
            "risk": m["risk"], "work_orders": m["actions"],
            "yearly_outlook": {"replications": o.get("replications"), "mc_rate_pct_recommended": pct(o.get("mc_mean")),
                               "mc_rate_pct_p10_recommended": pct(o.get("mc_p10")),
                               "mc_rate_pct_rule_based": pct(o.get("rule_mc_mean")),
                               "cost_change_pct": pct(o.get("cost_change"))} if o else None}


YEAR = "each replication is one simulated year (365 days); values are means over replications"


def _policy_stats(res: dict) -> dict:
    out = {}
    for pol, k in (("optimized", "recommended"), ("rule_based", "rule_based")):
        p = res["policies"].get(pol)
        if not p:
            continue
        out[k] = {"mc_rate_pct_year_mean": pct(p["readiness_mean"]["mean"]),
                  "mc_rate_pct_p10_of_years": pct(p["readiness_mean"]["p10"]),
                  "base_days_below_demand_per_year_all_bases": r1(p["shortfall_days"]["mean"]),
                  "unscheduled_removals_per_year_fleet": r1(p["unscheduled_removals"]["mean"]),
                  "aircraft_days_down_per_year_fleet": r1(p["aircraft_down_days"]["mean"]),
                  "total_cost_per_year_relative_units": r1(p["total_cost"]["mean"]),
                  "kit_wait_days_mean_per_removal": round(p["kit_wait_mean"]["mean"], 2)}
        for live in ("nmcm_days", "nmcs_days"):
            if live in p:
                out[k][f"{live.split('_')[0]}_aircraft_days_per_year_fleet"] = r1(p[live]["mean"])
    if "recommended" in out and "rule_based" in out:
        a, b = (out[x]["total_cost_per_year_relative_units"] for x in ("recommended", "rule_based"))
        out["cost_change_pct_recommended_vs_rule_based"] = round(100 * (a - b) / b, 1) if b else None
    return out


def compare_policies() -> dict:
    from nabiz.api.routes import scenarios
    res = scenarios.plan_compare()["result"]
    return {"conditions": "normal conditions", "period": YEAR, "replications": res["replications"],
            **_policy_stats(res)}


def get_scenario(name: str) -> dict:
    from nabiz.api.routes import scenarios
    if name not in REPORT_SCENARIOS:
        raise NabizError("scenario.not_found", status=404)
    sid = next(s["scenario_id"] for s in scenarios.list_scenarios()["scenarios"] if s["name"] == name)
    res = scenarios.get_scenario(sid)["result"]
    base = scenarios.plan_compare()["result"]
    return {"scenario": name, "description": REPORT_SCENARIOS[name], "period": YEAR, "replications": res["replications"],
            "result": _policy_stats(res),
            "normal_conditions": {"mc_rate_pct_year_mean_recommended": pct(base["policies"]["optimized"]["readiness_mean"]["mean"]),
                                  "mc_rate_pct_year_mean_rule_based": pct(base["policies"]["rule_based"]["readiness_mean"]["mean"])}}


def run_what_if(tempo_factor: float | None = None, lead_time_factor: float | None = None,
                kit_service_level: float | None = None) -> dict:
    from nabiz.api.routes import scenarios
    ov = {k: float(v) for k, v in (("tempo_factor", tempo_factor), ("lead_time_factor", lead_time_factor),
                                   ("kit_service_level", kit_service_level)) if v is not None}
    if not ov:
        raise NabizError("request.invalid", field="what_if")
    r = scenarios.run_scenario(scenarios.ScenarioRequest(overrides=ov, save=False))
    return {"overrides": ov, "saved": False, "period": YEAR, "replications": r["result"]["replications"],
            "result": _policy_stats(r["result"]),
            "normal_conditions_same_years_recommended": _policy_stats(r["baseline"])["recommended"],
            "note": "Computed now, not saved. Fewer replications than the stored report scenarios."}


def run_shock(shocks: list[dict]) -> dict:
    from nabiz.api.routes import scenarios
    req = scenarios.ShockRequest(shocks=[{**s, "base": _base(s.get("base"))} for s in shocks])
    r = scenarios.run_shock(req)
    s = r["summary"]
    return {"shocks": r["shocks"], "replications": r["replications"], "policy": "recommended",
            "affected_period": r["affected"],
            "comparison": {"mc_rate_pct_year": {"normal": pct(s["year_mc"]["base"]), "with_shocks": pct(s["year_mc"]["shock"])},
                           "mc_rate_pct_affected_period": {"normal": pct(s["affected_mc"]["base"]),
                                                           "with_shocks": pct(s["affected_mc"]["shock"])},
                           "lowest_daily_mc_rate_pct": {"normal": pct(s["lowest_mc"]["base"]),
                                                        "with_shocks": pct(s["lowest_mc"]["shock"]),
                                                        "day": s["lowest_mc"]["day"]},
                           "aircraft_days_not_mission_capable": {k: r1(v) for k, v in s["lost_aircraft_days"].items() if k != "day"},
                           "nmcm_aircraft_days_affected_period": {k: r1(v) for k, v in s["affected_nmcm_days"].items()},
                           "nmcs_aircraft_days_affected_period": {k: r1(v) for k, v in s["affected_nmcs_days"].items()}},
            "note": "Same simulated years with and without the shocks. Not saved."}


def get_alert_accuracy() -> dict:
    from nabiz.api.routes import fleet
    a = fleet.alert_accuracy()
    lv = a["levels"]
    return {"engines": a["engines"], "flights": a["flights"], "method": "out-of-fold predictions",
            "critical_within_7_days": {"recall_pct": pct(lv["critical"]["recall"]), "precision_pct": pct(lv["critical"]["precision"])},
            "warning_or_worse_within_30_days": {"recall_pct": pct(lv["warning_or_worse"]["recall"]),
                                                "precision_pct": pct(lv["warning_or_worse"]["precision"])},
            "late_miss_pct": pct(a["late_miss_rate"]),
            "critical_flags_within_warning_window_pct": pct(a["critical_flags_within_warning"]),
            "early_flag_median_days_ahead": a["early_flag_true_days_median"],
            "warning_time_first_critical_flag": {"mean_flights": r1(a["lead_time"].get("mean_flights")),
                                                 "mean_days": r1(a["lead_time"].get("mean_days")),
                                                 "engines_flagged": a["lead_time"]["engines_flagged"],
                                                 "engines_not_flagged_critical": a["lead_time"]["engines_missed"]},
            "early_alarms_per_1000_flights": r1(a["early_alarms"]["per_1000_flights"]),
            "early_alarm_definition": "Critical shown while more than 14 days of life truly remained"}


# ---------------------------------------------------------------- şema (OpenAI "tools")
def _fn(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}


BASE_P = {"type": "string", "enum": list(BASES), "description": "TRN = Training (Eğitim), AIR = Airlift (Nakliye), PAT = Patrol (Devriye)"}
SCHEMAS = [
    _fn("get_fleet_status", "Today's MC rate (fleet and per base), aircraft ready, NMCM/NMCS, spare engines, risk counts per base."),
    _fn("list_engines", "Engines at risk (most urgent first) with remaining-life interval in days, predicted fault, planned removal.",
        {"base": BASE_P, "risk": {"type": "string", "enum": ["Critical", "Warning", "Normal"]}}),
    _fn("get_engine", "One engine in detail: remaining life interval (days and flights), reasons, fault probabilities, kits.",
        {"esn": {"type": "string", "description": "engine serial, e.g. ESN-40646"}}, ["esn"]),
    _fn("get_alerts", "Today's priority alerts."),
    _fn("get_maintenance_plan", "Planned engine removals for the next 30 days and bay load.",
        {"policy": {"type": "string", "enum": ["optimized", "rule_based"], "description": "optimized = recommended plan"}}),
    _fn("get_parts", "Kit stock per module (on hand, in transit, lead time) and engines at parts risk."),
    _fn("get_work_orders", "Work orders (read only): counts by status and list.",
        {"status": {"type": "string", "enum": ["open", "assigned", "completed", "cancelled"]}}),
    _fn("get_manager_summary", "Last 30 days MC rate and NMCM/NMCS days, risk, open actions, yearly outlook."),
    _fn("compare_policies", "Recommended plan against rule-based plan over one simulated year, normal conditions."),
    _fn("get_scenario", "Stored report scenario results (30 replications, both policies). Prefer this when it matches.",
        {"name": {"type": "string", "enum": list(REPORT_SCENARIOS),
                  "description": "; ".join(f"{k}: {v}" for k, v in REPORT_SCENARIOS.items())}}, ["name"]),
    _fn("run_what_if", "Compute a what-if not in the stored scenarios (10 replications, about 10 s, not saved). "
        "Factors are multipliers: tempo 1.2 = +20 %.",
        {"tempo_factor": {"type": "number", "minimum": 0.5, "maximum": 2.0},
         "lead_time_factor": {"type": "number", "minimum": 0.5, "maximum": 3.0},
         "kit_service_level": {"type": "number", "minimum": 0.5, "maximum": 0.99}}),
    _fn("run_shock", "Temporary shocks with start day, duration and severity, compared with normal conditions (not saved). "
        "supplier: kit lead time x severity (1.5-4); bay_loss: severity = bays lost at one base; surge: tempo x severity (1.1-2).",
        {"shocks": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["supplier", "bay_loss", "surge"]},
            "start": {"type": "integer", "minimum": 0}, "duration": {"type": "integer", "minimum": 1},
            "severity": {"type": "number"}, "base": BASE_P}, "required": ["kind", "start", "duration", "severity"]}}},
        ["shocks"]),
    _fn("get_alert_accuracy", "How often the risk classes were right (out-of-fold over 90 engines)."),
]

# ad -> (fonksiyon, gün ister mi, API yolu)
REGISTRY: dict[str, tuple[Callable[..., dict], bool, str]] = {
    "get_fleet_status": (get_fleet_status, True, "GET /fleet/summary"),
    "list_engines": (list_engines, True, "GET /engines"),
    "get_engine": (get_engine, True, "GET /engines/{id}"),
    "get_alerts": (get_alerts, True, "GET /alerts"),
    "get_maintenance_plan": (get_maintenance_plan, True, "GET /plan"),
    "get_parts": (get_parts, True, "GET /parts"),
    "get_work_orders": (get_work_orders, True, "GET /work-orders"),
    "get_manager_summary": (get_manager_summary, True, "GET /fleet/manager-summary"),
    "compare_policies": (compare_policies, False, "GET /plan/compare"),
    "get_scenario": (get_scenario, False, "GET /scenarios/{id}"),
    "run_what_if": (run_what_if, False, "POST /scenarios (save: false)"),
    "run_shock": (run_shock, False, "POST /scenarios/shock"),
    "get_alert_accuracy": (get_alert_accuracy, False, "GET /model/alert-accuracy"),
}


def run(name: str, args: dict[str, Any], day: int) -> dict:
    """Aracı çalıştırır. Bilinmeyen araç veya hatalı argüman modele hata metni olarak döner (sohbet sürer)."""
    if name not in REGISTRY:
        return {"error": f"unknown tool {name}"}
    fn, needs_day, _ = REGISTRY[name]
    args = {k: v for k, v in (args or {}).items() if k != "day"}       # gün sadece istekten gelir
    try:
        return fn(day, **args) if needs_day else fn(**args)
    except NabizError as e:
        return {"error": str(e)}
    except (TypeError, ValueError) as e:
        return {"error": f"invalid arguments: {e}"}
