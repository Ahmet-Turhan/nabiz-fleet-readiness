"""Faz 2 testleri: filo tutarlılığı, tekrar üretilebilirlik, veritabanı = CSV."""
import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.fleet import generate  # noqa: E402

needs_data = pytest.mark.skipif(not config.path("artifacts/oof_predictions.csv").exists(),
                                reason="Phase 1 artifacts not built")


@pytest.fixture(scope="module")
def fleet():
    return generate.build()


def test_kits_for_mode():
    assert generate.kits_for_mode("HPT+LPT") == ["HPT", "LPT"]
    assert len(generate.kits_for_mode("fan+LPC+HPC+HPT+LPT")) == 5


def test_capacity_validation_rejects_too_many_aircraft():
    cfg = copy.deepcopy(config.load("fleet"))
    cfg["bases"][0]["aircraft"] = 14  # 28 motor > 26
    with pytest.raises(ValueError):
        generate.validate_capacity(cfg, {1: 26, 2: 32, 3: 32})


@needs_data
def test_counts_match_config(fleet):
    cfg = config.load("fleet")
    n_ac = sum(b["aircraft"] for b in cfg["bases"])
    assert len(fleet["aircraft"]) == n_ac == 34
    assert len(fleet["engine"]) == 90
    assert len(fleet["engine_installation"]) == n_ac * cfg["general"]["engines_per_aircraft"]
    assert (fleet["engine"].location == "depot").sum() == 22


@needs_data
def test_every_aircraft_has_two_engines_of_its_base_class(fleet):
    inst = fleet["engine_installation"].merge(fleet["engine"], on="engine_id").merge(
        fleet["aircraft"], on="aircraft_id", suffixes=("", "_ac"))
    assert (inst.groupby("aircraft_id").position.apply(sorted).apply(tuple) == (1, 2)).all()
    assert (inst.base_id == inst.base_id_ac).all()
    cls = fleet["base"].set_index("base_id").flight_class
    assert (inst.flight_class == inst.base_id.map(cls)).all()
    assert inst.engine_id.is_unique


@needs_data
def test_day0_position_is_inside_life(fleet):
    e = fleet["engine"].merge(fleet["engine_truth"], on="engine_id")
    inst = e[e.location == "installed"]
    assert (inst.flights_flown_day0 >= 1).all() and (inst.flights_flown_day0 < inst.total_flights).all()
    assert (e[e.location == "depot"].flights_flown_day0 == 0).all()


@needs_data
def test_every_flight_has_prediction_and_ordered_interval(fleet):
    p = fleet["prediction"]
    assert len(p) == len(fleet["engine_flight"])
    assert (p.rul_low <= p.rul_mid).all() and (p.rul_mid <= p.rul_high).all() and (p.rul_low >= 0).all()
    prob = p.filter(like="p_").sum(axis=1)
    assert prob.between(0.999, 1.001).all()


@needs_data
def test_truth_not_in_operational_tables(fleet):
    for name in ("engine", "prediction", "engine_flight"):
        assert not {"true_fault_mode", "total_flights", "rul", "hs"} & set(fleet[name].columns)


@needs_data
def test_same_seed_same_fleet(fleet):
    again = generate.build()
    for name in ("engine", "engine_installation"):
        pd.testing.assert_frame_equal(fleet[name], again[name])


def _db_engine():
    try:
        from nabiz.db.connection import get_engine
        eng = get_engine()
        with eng.connect() as c:
            c.exec_driver_sql("SELECT 1 FROM dbo.engine WHERE 1 = 0")
        return eng
    except Exception:
        return None


@needs_data
def test_database_matches_generated_tables(fleet):
    eng = _db_engine()
    if eng is None:
        pytest.skip("NABIZ database not reachable")
    with eng.connect() as c:
        for name, df in fleet.items():
            assert c.exec_driver_sql(f"SELECT COUNT(*) FROM dbo.{name}").scalar() == len(df), name
        n = c.exec_driver_sql("SELECT COUNT(*) FROM dbo.v_engine_status_day0").scalar()
    assert n == len(fleet["engine_installation"])


@needs_data
def test_serial_numbers_reproducible_and_do_not_change_fleet(fleet):
    """Seri numaraları ayrı bir rastgele akıştan gelir: aynı seed aynı numaralar, filonun geri kalanı aynı."""
    import re
    e = fleet["engine"]
    assert e.serial_number.is_unique and e.serial_number.map(lambda s: bool(re.fullmatch(r"ESN-\d{5}", s))).all()
    again = generate.build()["engine"]
    pd.testing.assert_frame_equal(e, again)
