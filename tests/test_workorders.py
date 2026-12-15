"""İş emirleri ve karar kaydı (Faz 7, C1): geçiş kuralları (veritabanısız) ve API (veritabanıyla)."""
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)

from nabiz.api.workorders import TRANSITIONS, next_status, overtaken, validate_assignment  # noqa: E402
from nabiz.errors import NabizError  # noqa: E402


# --- Kurallar ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("status,action,new", [(s, a, n) for (s, a), n in TRANSITIONS.items()])
def test_allowed_transitions(status, action, new):
    assert next_status(status, action) == new


@pytest.mark.parametrize("status,action", [("open", "complete"), ("completed", "assign"), ("completed", "cancel"),
                                           ("cancelled", "assign"), ("cancelled", "complete")])
def test_forbidden_transitions(status, action):
    with pytest.raises(NabizError) as e:
        next_status(status, action)
    assert e.value.code == "work_order.transition" and e.value.status == 409


def test_note_keeps_status_in_any_state():
    for s in ("open", "assigned", "completed", "cancelled"):
        assert next_status(s, "note") == s


def test_assignment_bounds():
    validate_assignment(2, 80, 77, 2, 365)
    for bay, day, code in ((3, 80, "work_order.bay_range"), (0, 80, "work_order.bay_range"),
                           (1, 76, "work_order.day_range"), (1, 366, "work_order.day_range"),
                           (None, 80, "work_order.assignment_missing")):
        with pytest.raises(NabizError) as e:
            validate_assignment(bay, day, 77, 2, 365)
        assert e.value.code == code


def test_overtaken_only_for_active_orders_whose_engine_left_the_aircraft():
    assert overtaken("open", "TRN-10", {"status": "in_overhaul", "aircraft_id": None})
    assert overtaken("assigned", "TRN-10", {"status": "installed", "aircraft_id": "TRN-02"})
    assert not overtaken("open", "TRN-10", {"status": "in_maintenance", "aircraft_id": "TRN-10"})
    assert not overtaken("completed", "TRN-10", {"status": "in_overhaul", "aircraft_id": None})


# --- API --------------------------------------------------------------------------------------------------------------
def _client():
    try:
        from fastapi.testclient import TestClient

        from nabiz.api.main import app
        from nabiz.db.connection import get_engine
        with get_engine().connect() as c:
            if c.exec_driver_sql("SELECT OBJECT_ID('dbo.work_order')").scalar() is None:
                return None
        return TestClient(app)
    except Exception:
        return None


C = _client()
needs_db = pytest.mark.skipif(C is None, reason="database with work-order tables not available")


@pytest.fixture
def created():
    """Testin açtığı iş emirleri sonunda silinir (kullanıcının kayıtlarına dokunulmaz)."""
    ids: list[int] = []
    yield ids
    from nabiz.db.connection import get_engine
    with get_engine().begin() as c:
        for i in ids:
            c.exec_driver_sql("DELETE FROM dbo.decision_log WHERE work_order_id = ?", (i,))
            c.exec_driver_sql("DELETE FROM dbo.work_order WHERE work_order_id = ?", (i,))


def _first_installed(day: int) -> str:
    rows = C.get(f"/engines?day={day}").json()["engines"]
    return next(r["serial"] for r in rows if r["status"] == "installed")


@needs_db
def test_work_order_lifecycle_and_audit_trail(created):
    serial = _first_installed(77)
    r = C.post("/work-orders", json={"engine": serial, "sim_day": 77, "role": "planner", "source": "alert",
                                     "source_alert": "engine.risk_up"})
    assert r.status_code == 200, r.text
    wo = r.json()
    created.append(wo["work_order_id"])
    assert wo["serial"] == serial and wo["status"] == "open" and wo["source_alert"] == "engine.risk_up"
    assert C.post("/work-orders", json={"engine": serial, "sim_day": 77, "role": "planner"}).json()["code"] \
        == "work_order.active_exists"
    act = lambda **kw: C.post(f"/work-orders/{wo['work_order_id']}/actions", json={"sim_day": 77, "role": "planner", **kw})
    assert act(action="complete").status_code == 409
    assert act(action="assign", bay=99, day=80).json()["code"] == "work_order.bay_range"
    assert act(action="assign", bay=1, day=80).json()["status"] == "assigned"
    assert act(action="cancel").json()["code"] == "work_order.detail_required"
    done = act(action="complete", role="manager").json()
    assert done["status"] == "completed"
    assert [(x["action"], x["from_status"], x["to_status"], x["role"]) for x in done["log"]] == [
        ("created", None, "open", "planner"), ("assigned", "open", "assigned", "planner"),
        ("completed", "assigned", "completed", "manager")]
    listed = C.get("/work-orders?day=77").json()
    assert any(w["work_order_id"] == wo["work_order_id"] for w in listed["work_orders"])


@needs_db
def test_alert_source_needs_a_known_code_and_depot_engines_are_refused(created):
    serial = _first_installed(77)
    r = C.post("/work-orders", json={"engine": serial, "sim_day": 77, "role": "planner", "source": "alert",
                                     "source_alert": "made.up"})
    assert r.json()["code"] == "work_order.unknown_alert"
    from nabiz.api import state as S
    st = S.day_state(77)
    spare = S.serials()[next(e for e, v in S.engine_status(st).items() if v["status"] == "spare")]
    assert C.post("/work-orders", json={"engine": spare, "sim_day": 77, "role": "planner"}).json()["code"] \
        == "work_order.not_installed"


@needs_db
def test_work_orders_do_not_change_the_simulation(created):
    from nabiz.api import state as S
    before = C.get("/fleet/summary?day=120").json()
    wo = C.post("/work-orders", json={"engine": _first_installed(100), "sim_day": 100, "role": "planner"}).json()
    created.append(wo["work_order_id"])
    S.day_state.cache_clear()
    assert C.get("/fleet/summary?day=120").json() == before
