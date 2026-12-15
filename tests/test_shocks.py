"""Senaryo şokları (Faz 7, C3): şoksuz eşitlik, her şokun etkisi, doğrulama ve uç nokta."""
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)

from nabiz import config  # noqa: E402
from nabiz.api.shocks_service import affected_period, validate  # noqa: E402
from nabiz.errors import NabizError  # noqa: E402
from nabiz.optimization.policy import RuleBasedPolicy  # noqa: E402
from nabiz.simulation import runner  # noqa: E402
from nabiz.simulation.model import FleetSimulation  # noqa: E402
from nabiz.simulation.shocks import Shock  # noqa: E402

HAVE_ARTIFACTS = config.path("artifacts/oof_predictions.csv").exists()
needs_artifacts = pytest.mark.skipif(not HAVE_ARTIFACTS, reason="Phase 1 artifacts not built")
LIM = config.load("api")["shocks"]


def _run(shocks=(), seed=101):
    sim = FleetSimulation(runner.load_data(), RuleBasedPolicy(), runner.settings(), seed, shocks)
    return sim, sim.run()


# --- Simülasyon ---------------------------------------------------------------------------------------------------
@needs_artifacts
def test_neutral_shocks_leave_results_unchanged():
    """Şiddeti 1 olan dalga ve tedarikçi şoku, şoksuz koşuyla birebir aynı sonuç vermeli (ayrı rastgele akış)."""
    _, plain = _run()
    _, neutral = _run((Shock("surge", 0, 366, 1.0), Shock("supplier", 0, 366, 1.0)))
    assert plain.summary == neutral.summary
    assert plain.daily.equals(neutral.daily)


@needs_artifacts
def test_surge_adds_flights_only_in_its_window_and_base():
    sim, _ = _run((Shock("surge", 50, 20, 1.8, "AIR"),))
    extra = sim.extra_sorties
    air = np.array([sim.base_of[ac] == "AIR" for ac in sim.aircraft])
    assert extra[50:70][:, air].sum() > 0
    assert extra[:50].sum() == extra[70:].sum() == extra[:, ~air].sum() == 0


@needs_artifacts
def test_losing_every_bay_stops_engine_changes_at_that_base():
    cap = runner.load_data().bases["AIR"].capacity
    _, r = _run((Shock("bay_loss", 60, 60, cap, "AIR"),))
    ev = r.events
    rem = ev[ev.event.str.endswith("_removal") & (ev.base_id == "AIR")]
    # pencereden önce başlayan değişimler en geç birkaç günde biter; pencerede yeni değişim bitmez
    max_change = max(runner.load_data().maintenance[f"{k}_engine_change_days"] for k in ("scheduled", "unscheduled"))
    assert not ((rem.end_day > 60 + max_change) & (rem.end_day < 120)).any()
    _, plain = _run()
    assert r.summary["nmcm_days"] > plain.summary["nmcm_days"]


@needs_artifacts
def test_supplier_shock_delays_kits_and_costs_readiness():
    _, plain = _run()
    _, r = _run((Shock("supplier", 30, 120, 3.0),))
    assert r.summary["kit_wait_mean"] > plain.summary["kit_wait_mean"]
    assert r.summary["readiness_mean"] <= plain.summary["readiness_mean"]


# --- Doğrulama ve karşılaştırma -----------------------------------------------------------------------------------
@pytest.mark.parametrize("shocks,code", [
    ([], "shock.count"),
    ([Shock("supplier", 0, 10, 2.0)] * 4, "shock.count"),
    ([Shock("supplier", 300, 100, 2.0)], "shock.window"),
    ([Shock("supplier", 0, 10, 9.0)], "shock.severity_range"),
    ([Shock("surge", 0, 10, 1.5, "XXX")], "scenario.unknown_base"),
    ([Shock("bay_loss", 0, 10, 1)], "shock.base_required"),
    ([Shock("bay_loss", 0, 10, 3, "AIR")], "shock.severity_range"),
])
def test_invalid_shocks_are_refused(shocks, code):
    with pytest.raises(NabizError) as e:
        validate(shocks, {"AIR": 2, "TRN": 2}, 365, LIM)
    assert e.value.code == code


def test_affected_period_ends_when_the_curve_is_back_to_normal():
    rng = np.random.default_rng(0)
    base = 0.98 + rng.normal(0, 0.002, size=(10, 100))
    shock = base.copy()
    shock[:, 40:60] -= 0.18                 # her yılda aynı düşüş: anlamlı; 7 günlük ortalama ~66. günde normale döner
    start, end, recovered = affected_period(base, shock, 30, 0.01)
    assert recovered and 40 <= start <= 41 and 60 <= end <= 67
    assert affected_period(base, base, 30, 0.01) == (30, 30, True)
    still = base.copy()
    still[:, 90:] -= 0.2
    assert affected_period(base, still, 30, 0.01)[2] is False


def test_a_single_day_is_not_an_effect():
    base = np.full((10, 100), 0.98) + np.random.default_rng(1).normal(0, 0.001, size=(10, 100))
    shock = base.copy()
    shock[:, 50] -= 0.3                     # 7 günlük ortalamada da kısa bir çukur; 3 gün sürmezse sayılmaz
    shock[:, 51:] = base[:, 51:]
    start, end, _ = affected_period(base, shock, 0, 0.05)
    assert start == end


def test_noise_alone_is_not_an_effect():
    """Tek bir yıldaki büyük ama tutarsız düşüş (diğer 9 yıl aynı) anlamlı değil, etki sayılmaz."""
    base = np.full((10, 100), 0.98)
    shock = base.copy()
    shock[3, 50:60] = 0.70
    assert affected_period(base, shock, 0, 0.01) == (0, 0, True)


# --- Uç nokta -----------------------------------------------------------------------------------------------------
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


C = _client() if HAVE_ARTIFACTS else None


@pytest.mark.skipif(C is None, reason="database with Phase 2-3 data not available")
def test_shock_endpoint_returns_both_curves_and_refuses_bad_input():
    r = C.post("/scenarios/shock", json={"shocks": [{"kind": "bay_loss", "start": 60, "duration": 60, "severity": 2,
                                                     "base": "AIR"}]})
    assert r.status_code == 200, r.text
    d = r.json()
    horizon = runner.settings().horizon_days
    assert len(d["daily"]["base_mc"]) == len(d["daily"]["shock_mc"]) == horizon + 1
    assert d["summary"]["affected_mc"]["shock"] < d["summary"]["affected_mc"]["base"]
    assert 60 <= d["affected"]["start"] < 120 and d["replications"] == config.load("simulation")["run"]["ui_replications"]
    bad = C.post("/scenarios/shock", json={"shocks": [{"kind": "surge", "start": 0, "duration": 10, "severity": 5}]})
    assert bad.status_code == 400 and bad.json()["code"] == "shock.severity_range"


def test_smoothing_is_a_trailing_mean():
    from nabiz.api.shocks_service import smooth
    v = np.array([1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0])
    out = smooth(v)
    assert out[0] == 1.0 and out[1] == 0.5 and out[6] == pytest.approx(4 / 7) and out[7] == pytest.approx(3 / 7)
