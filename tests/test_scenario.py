"""Faz 3c testleri: senaryo motoru doğrulaması ve baz-stok hesabı."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.simulation import scenario as sc  # noqa: E402

needs_data = pytest.mark.skipif(not config.path(config.load("ml")["features"]["output_csv"]).exists(),
                                reason="processed data not built")


def test_poisson_quantile():
    assert sc.poisson_quantile(0.0, 0.9) == 0
    assert sc.poisson_quantile(10.0, 0.5) == 10


def test_base_stock_reproduces_config_at_90_percent():
    cfg = config.load("fleet")
    assert sc.base_stock(cfg, 0.90) == {k: v["initial_stock"] for k, v in cfg["modules"].items()}


def test_higher_service_level_never_lowers_stock():
    cfg = config.load("fleet")
    lo, hi = sc.base_stock(cfg, 0.75), sc.base_stock(cfg, 0.95)
    assert all(hi[k] >= lo[k] for k in lo)


@needs_data
def test_shortcuts_apply_and_base_config_untouched():
    base = config.load("fleet")
    before = [b["sorties_per_week"] for b in base["bases"]]
    cfg = sc.apply({"tempo_factor": 2.0, "lead_time_factor": 2.0})
    assert [b["sorties_per_week"] for b in cfg["bases"]] == [x * 2 for x in before]
    assert cfg["modules"]["HPT"]["lead_time_days"] == 2 * base["modules"]["HPT"]["lead_time_days"]
    assert [b["sorties_per_week"] for b in base["bases"]] == before


@needs_data
def test_tempo_increase_raises_service_level_stock():
    s1 = sc.apply({"kit_service_level": 0.9})
    s2 = sc.apply({"kit_service_level": 0.9, "tempo_factor": 1.5})
    assert sc.stock_investment(s2) > sc.stock_investment(s1)


@needs_data
@pytest.mark.parametrize("bad", [{"general.seed": 1}, {"bases.TRN.aircraft": 14}, {"bases.XXX.aircraft": 2},
                                 {"tempo_factor": 0}, {"kit_service_level": 1.0}, {"costs.unscheduled_removal": -1},
                                 {"bases.TRN.hours_per_sortie": 3}])
def test_invalid_scenarios_rejected(bad):
    with pytest.raises(sc.ScenarioError):
        sc.apply(bad)
