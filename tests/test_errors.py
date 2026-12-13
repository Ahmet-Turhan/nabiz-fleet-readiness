"""Kodlu hatalar (D-063): her hata bilinen bir kodla gelir, metni şablondan kurulur, süreçler arası taşınabilir."""
import pickle
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.errors import MESSAGES, NabizError  # noqa: E402
from nabiz.simulation import scenario as sc  # noqa: E402

SRC = Path(__file__).resolve().parents[1] / "src" / "nabiz"
# kapasite kontrolü motor havuzunu işlenmiş veriden okur; veri yoksa (CI, paket öncesi) o durum atlanır
needs_data = pytest.mark.skipif(not config.path(config.load("ml")["features"]["output_csv"]).exists(),
                                reason="processed data not built")


def test_unknown_code_is_a_bug():
    with pytest.raises(KeyError):
        NabizError("no.such.code")


def test_error_survives_pickling():
    e = sc.ScenarioError("scenario.not_positive", param="tempo_factor")
    back = pickle.loads(pickle.dumps(e))
    assert type(back) is sc.ScenarioError and back.body() == e.body() and back.status == 400


def test_every_code_used_in_source_is_defined_and_every_defined_code_is_used():
    code = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py") if p.name != "errors.py")
    used = set(re.findall(r'(?:NabizError|ScenarioError)\(\s*"([\w.]+)"', code))
    assert used <= set(MESSAGES), used - set(MESSAGES)
    # request.invalid ve server.error main.py'de, diğerleri raise noktalarında
    assert set(MESSAGES) <= used, set(MESSAGES) - used
    assert "HTTPException(" not in code and "raise ValueError(" not in (SRC / "simulation" / "scenario.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("overrides, code", [
    ({"tempo_factor": 0}, "scenario.not_positive"),
    ({"kit_service_level": 1.5}, "scenario.service_level_range"),
    ({"bases.XXX.aircraft": 3}, "scenario.unknown_base"),
    ({"general.seed": 1}, "scenario.not_adjustable"),
    pytest.param({"bases.TRN.aircraft": 99}, "fleet.capacity", marks=needs_data),
])
def test_invalid_scenarios_carry_codes(overrides, code):
    with pytest.raises(NabizError) as e:
        sc.apply(overrides)
    assert e.value.code == code
