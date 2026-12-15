"""İş emirleri ve karar kaydı uç noktaları (Faz 7, C1). Yalnızca kayıt tutar; simülasyon aynı kalır."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nabiz.api import state as S
from nabiz.api.alerts import SEVERITY
from nabiz.api.workorders import LOG_ACTION, next_status, overtaken, validate_assignment
from nabiz.db.connection import get_engine
from nabiz.errors import NabizError

router = APIRouter(tags=["work orders"])
Role = Literal["planner", "manager"]


class CreateRequest(BaseModel):
    engine: str = Field(..., description="ESN (serial) or engine id")
    sim_day: int = Field(..., ge=0)
    role: Role
    source: Literal["alert", "plan", "manual"] = "manual"
    source_alert: str | None = Field(None, max_length=32)
    note: str | None = Field(None, max_length=400)


class ActionRequest(BaseModel):
    action: Literal["assign", "complete", "cancel", "note"]
    sim_day: int = Field(..., ge=0)
    role: Role
    bay: int | None = None
    day: int | None = None
    detail: str | None = Field(None, max_length=400)


COLS = ("work_order_id, engine_id, base_id, aircraft_id, source, source_alert, created_sim_day, planned_day, kits, "
        "assigned_bay, assigned_day, status, note, created_at, updated_at")


def _item(r, status: dict, serials: dict) -> dict:
    d = dict(r._mapping)
    sim = status.get(d["engine_id"], {"status": "unknown", "aircraft_id": None})
    d.update(serial=serials[d["engine_id"]], kits=d["kits"].split() if d["kits"] else [],
             created_at=d["created_at"].isoformat() + "Z", updated_at=d["updated_at"].isoformat() + "Z",
             sim_status=sim["status"], overtaken=overtaken(d["status"], d["aircraft_id"], sim))
    return d


def _capacity(base_id: str) -> int:
    return S.fleet_data().bases[base_id].capacity


def _get(c, wo_id: int):
    r = c.execute(text(f"SELECT {COLS} FROM dbo.work_order WHERE work_order_id = :i"), {"i": wo_id}).first()
    if r is None:
        raise NabizError("work_order.not_found", status=404)
    return r


@router.get("/work-orders")
def list_work_orders(day: int = Query(0, ge=0), status: str | None = Query(None, pattern="^(open|assigned|completed|cancelled)$")) -> dict:
    """Bütün iş emirleri (yeniden eskiye); simülasyonun o günkü durumu ve 'simülasyon geçti' işaretiyle."""
    st = S.day_state(day)
    eng_status, serials = S.engine_status(st), S.serials()
    with get_engine().connect() as c:
        rows = c.execute(text(f"SELECT {COLS} FROM dbo.work_order " + ("WHERE status = :s " if status else "")
                              + "ORDER BY work_order_id DESC"), {"s": status}).fetchall()
    items = [_item(r, eng_status, serials) for r in rows]
    counts = {k: sum(i["status"] == k for i in items) for k in ("open", "assigned", "completed", "cancelled")}
    return {"day": st.day, "counts": counts, "work_orders": items,
            "note": "Work orders are a decision record; they do not change the simulation."}


@router.get("/work-orders/{wo_id}")
def get_work_order(wo_id: int, day: int = Query(0, ge=0)) -> dict:
    st = S.day_state(day)
    with get_engine().connect() as c:
        r = _get(c, wo_id)
        log = c.execute(text("SELECT log_id, action, from_status, to_status, role, sim_day, detail, created_at "
                             "FROM dbo.decision_log WHERE work_order_id = :i ORDER BY log_id"), {"i": wo_id}).fetchall()
    return {**_item(r, S.engine_status(st), S.serials()),
            "log": [{**dict(x._mapping), "created_at": x.created_at.isoformat() + "Z"} for x in log],
            "capacity": _capacity(r.base_id)}


@router.post("/work-orders")
def create_work_order(req: CreateRequest) -> dict:
    """Takılı bir motor için iş emri açar; üs, uçak, planlanan gün ve kitler o günkü durumdan doldurulur."""
    eid = S.resolve_engine(req.engine)
    if eid is None:
        raise NabizError("engine.unknown", status=404, engine=req.engine)
    if req.source == "alert" and req.source_alert not in SEVERITY:
        raise NabizError("work_order.unknown_alert", alert=req.source_alert or "")
    st = S.day_state(req.sim_day)
    info = S.engine_status(st)[eid]
    if info["status"] not in ("installed", "in_maintenance", "failed"):
        raise NabizError("work_order.not_installed", engine=S.serials()[eid])
    row = S.engine_row(eid, info, st)
    mode = row["diagnosis"]["predicted_mode"]
    params = {"e": eid, "b": info["base_id"], "a": info["aircraft_id"], "src": req.source,
              "alert": req.source_alert if req.source == "alert" else None, "d": st.day,
              "p": row["planned_removal_day"], "k": " ".join(S.kits_for(mode)) if mode else None, "n": req.note}
    try:
        with get_engine().begin() as c:
            wo_id = c.execute(text(
                "INSERT INTO dbo.work_order (engine_id, base_id, aircraft_id, source, source_alert, created_sim_day, "
                "planned_day, kits, note) OUTPUT INSERTED.work_order_id VALUES (:e, :b, :a, :src, :alert, :d, :p, :k, :n)"),
                params).scalar()
            c.execute(text("INSERT INTO dbo.decision_log (work_order_id, action, from_status, to_status, role, sim_day, detail) "
                           "VALUES (:i, 'created', NULL, 'open', :r, :d, :n)"), {"i": wo_id, "r": req.role, "d": st.day, "n": req.note})
    except IntegrityError as e:
        if "ux_wo_active_engine" in str(e.orig):
            raise NabizError("work_order.active_exists", status=409, engine=S.serials()[eid]) from e
        raise
    return get_work_order(wo_id, st.day)


@router.post("/work-orders/{wo_id}/actions")
def act_on_work_order(wo_id: int, req: ActionRequest) -> dict:
    """Atama, tamamlama, iptal veya not; geçersiz geçiş 409. İptal için neden zorunlu."""
    day = min(req.sim_day, S.horizon())
    with get_engine().begin() as c:
        r = _get(c, wo_id)
        new = next_status(r.status, req.action)
        if req.action == "assign":
            validate_assignment(req.bay, req.day, day, _capacity(r.base_id), S.horizon())
        if req.action in ("cancel", "note") and not (req.detail or "").strip():
            raise NabizError("work_order.detail_required", action=req.action)
        detail = req.detail
        if req.action == "assign":
            detail = f"bay {req.bay}, day {req.day}" + (f": {req.detail}" if req.detail else "")
            c.execute(text("UPDATE dbo.work_order SET status = :s, assigned_bay = :b, assigned_day = :d, "
                           "updated_at = SYSUTCDATETIME() WHERE work_order_id = :i"),
                      {"s": new, "b": req.bay, "d": req.day, "i": wo_id})
        elif new != r.status:
            c.execute(text("UPDATE dbo.work_order SET status = :s, updated_at = SYSUTCDATETIME() WHERE work_order_id = :i"),
                      {"s": new, "i": wo_id})
        c.execute(text("INSERT INTO dbo.decision_log (work_order_id, action, from_status, to_status, role, sim_day, detail) "
                       "VALUES (:i, :a, :f, :t, :r, :d, :x)"),
                  {"i": wo_id, "a": LOG_ACTION[req.action], "f": r.status, "t": new, "r": req.role, "d": day, "x": detail})
    return get_work_order(wo_id, day)
