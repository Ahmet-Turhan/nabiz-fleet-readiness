"""Faz 3a testleri: simülasyon sanity check'leri (docs/architecture.md bölüm 10)."""
import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.optimization.policy import EngineView, PlanningSnapshot, RuleBasedPolicy  # noqa: E402
from nabiz.simulation import runner  # noqa: E402
from nabiz.simulation.model import FleetSimulation  # noqa: E402

pytestmark = pytest.mark.skipif(not config.path("artifacts/oof_predictions.csv").exists(),
                                reason="Phase 1 artifacts not built")


def unlimited_logistics(cfg: dict) -> dict:
    cfg = copy.deepcopy(cfg)
    for k in cfg["modules"].values():
        k["initial_stock"] = 1000
    cfg["maintenance"]["depot_overhaul_days"] = 1
    for b in cfg["bases"]:
        b["engine_change_bays"] = b["technician_teams"] = 50
    return cfg


def test_same_seed_same_result():
    data = runner.load_data()
    a = runner.run_one(data, RuleBasedPolicy(), 101).summary
    b = runner.run_one(data, RuleBasedPolicy(), 101).summary
    assert a == b


def test_common_random_numbers_do_not_depend_on_policy():
    data, s = runner.load_data(), runner.settings()
    x = FleetSimulation(data, RuleBasedPolicy(0), s, 7).sorties
    y = FleetSimulation(data, RuleBasedPolicy(7), s, 7).sorties
    assert (x == y).all()


def test_perfect_foresight_and_unlimited_capacity_gives_no_failures():
    """Gerçek RUL bilinir, kapasite sınırsız ve günlük planlama: sahada arıza olmamalı."""
    data = runner.load_data(unlimited_logistics(config.load("fleet")), oracle=True)
    s = runner.settings()
    s.plan_interval_days, s.critical_days = 1, 21
    for seed in (101, 102, 103):
        r = runner.run_one(data, RuleBasedPolicy(0), seed, s)
        assert r.summary["unscheduled_removals"] == 0
        assert r.summary["removals"] > 0


def test_higher_tempo_lowers_readiness():
    cfg = config.load("fleet")
    fast = copy.deepcopy(cfg)
    for b in fast["bases"]:
        b["sorties_per_week"] *= 1.5
    seeds = [101, 102, 103, 104]
    base = runner.run_replications(runner.load_data(cfg), [RuleBasedPolicy()], seeds).readiness_mean.mean()
    high = runner.run_replications(runner.load_data(fast), [RuleBasedPolicy()], seeds).readiness_mean.mean()
    assert high < base


def test_engines_are_conserved():
    """Her motor ya takılı, ya yedek, ya da overhaul'da: toplam her zaman 90."""
    data = runner.load_data()
    sim = FleetSimulation(data, RuleBasedPolicy(), runner.settings(), 101)
    r = sim.run()
    installed = {e for v in sim.installed.values() for e in v}
    spares = {e for st in sim.spares.values() for e in st.items}
    in_shop = {e for e in r.events.engine_id.dropna()} - installed - spares
    assert len(installed) == 68 and not installed & spares
    assert len(installed) + len(spares) + len(in_shop) == 90


def test_rule_plan_respects_capacity():
    views = [EngineView(f"e{i}", f"A{i}", "B", 10, 0.5, 2.0, "HPT", 1.0) for i in range(6)]
    snap = PlanningSnapshot(0, 10, views, {"B": 2}, {"B": [1] + [0] * 9}, {"B": 6}, {}, {}, {}, 2, 7, 30)
    plan = RuleBasedPolicy().plan(snap)
    assert len(plan) == 6
    load = [1] + [0] * 9
    for d in plan.values():
        for k in range(2):
            load[d + k] += 1
    assert max(load) <= 2


def test_rule_plan_ignores_normal_engines():
    views = [EngineView("e1", "A1", "B", 10, 50, 60, "fan", 100.0)]
    snap = PlanningSnapshot(0, 30, views, {"B": 2}, {"B": [0] * 30}, {"B": 1}, {}, {}, {}, 2, 7, 30)
    assert RuleBasedPolicy().plan(snap) == {}


@pytest.mark.parametrize("preorder", [False, True])
def test_kit_inventory_position_is_conserved(preorder):
    """Stok + yoldaki kit = hedef stok + kullanılmamış ön sipariş kredisi (bire bir yerine koyma politikası)."""
    data = runner.load_data()
    sim = FleetSimulation(data, RuleBasedPolicy(preorder_kits=preorder), runner.settings(), 101)
    sim.run()
    for k, v in data.kits.items():
        held = sim.kits[k].level + sim.kit_in_transit[k]
        waiting = len(sim.kits[k].get_queue)          # kit bekleyen overhaul'lar
        assert held - waiting == v["initial_stock"] + sim.preorder_credit[k], k


def test_parallel_replications_equal_serial():
    """Paralel koşu (süreç havuzu) seri koşuyla birebir aynı sonucu vermeli (seed'ler bağımsız)."""
    from concurrent.futures import ProcessPoolExecutor

    from nabiz.optimization.policy import RuleBasedPolicy
    data = runner.load_data()
    serial = runner.run_replications(data, [RuleBasedPolicy()], [101, 102, 103])
    with ProcessPoolExecutor(2) as ex:
        par = runner.run_replications(data, [RuleBasedPolicy()], [101, 102, 103], executor=ex)
    pd.testing.assert_frame_equal(serial, par)


def test_not_mission_capable_split_adds_up():
    """K11/K12: her gün ve üs için hazır + NMCM + NMCS = atanmış; NMCS gerçekten görülür (lojistik baskısında)."""
    cfg = copy.deepcopy(config.load("fleet"))
    for k in cfg["modules"].values():
        k["lead_time_days"] *= 3                 # yedek motor havuzunu boşaltacak kadar uzun teslim
    r = runner.run_one(runner.load_data(cfg), RuleBasedPolicy(), 101)
    d = r.daily
    assert (d.ready + d.nmcm + d.nmcs == d.assigned).all()
    assert (d.nmcm >= 0).all() and (d.nmcs >= 0).all()
    assert d.nmcs.sum() > 0 and d.nmcm.sum() > 0
    s = r.summary
    assert s["nmcm_days"] + s["nmcs_days"] == pytest.approx(s["aircraft_down_days"])


def test_unlimited_spares_means_no_supply_downtime():
    """Sınırsız lojistikte yedek motor hep vardır: NMCS sıfır, bütün kayıp bakım kaynaklı."""
    data = runner.load_data(unlimited_logistics(config.load("fleet")))
    r = runner.run_one(data, RuleBasedPolicy(), 101)
    assert r.summary["nmcs_days"] == 0 and r.summary["nmcm_days"] > 0


def test_spare_engine_count_is_adjustable_and_bounded():
    from nabiz.simulation import scenario
    from nabiz.simulation.scenario import ScenarioError
    base = runner.load_data()
    cfg = scenario.apply({"bases.AIR.spare_engines": 2})
    data = runner.load_data(cfg)
    assert len(data.spares["AIR"]) == 2 and data.spares["AIR"] == base.spares["AIR"][:2]
    assert len(data.spares["TRN"]) == len(base.spares["TRN"])              # diğer üsler değişmez
    with pytest.raises(ScenarioError) as e:
        scenario.apply({"bases.AIR.spare_engines": len(base.spares["AIR"]) + 1})
    assert e.value.code == "scenario.spares_range"
    with pytest.raises(ScenarioError):
        scenario.apply({"bases.AIR.spare_engines": 2.5})
    # Uçak eklenince yedek üst sınırı düşer
    with pytest.raises(ScenarioError):
        scenario.apply({"bases.TRN.aircraft": 11, "bases.TRN.spare_engines": len(base.spares["TRN"])})


def test_fewer_spares_means_more_supply_downtime():
    from nabiz.simulation import scenario
    full = runner.run_one(runner.load_data(), RuleBasedPolicy(), 101).summary
    few = runner.run_one(runner.load_data(scenario.apply({f"bases.{b}.spare_engines": 1 for b in ("TRN", "AIR", "PAT")})),
                  RuleBasedPolicy(), 101).summary
    assert few["nmcs_days"] > full["nmcs_days"]
    assert few["readiness_mean"] < full["readiness_mean"]
