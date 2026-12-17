"""Uyarı isabeti hesabı (B3): sentetik veriyle tanımların doğrulanması."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz.ml.alert_accuracy import alert_accuracy  # noqa: E402


def test_definitions_on_a_small_example():
    # günde 1 uçuş: gün = uçuş. Kritik <= 7, Uyarı <= 30
    oof = pd.DataFrame({
        "engine_id": ["A"] * 5,
        "rul":     [5, 6, 20, 50, 3],      # gerçek: K, K, U, N, K
        "rul_low": [4, 40, 6, 45, 2],      # tahmin: K, N, K, N, K
    })
    r = alert_accuracy(oof, {"A": 1.0}, 7, 30)
    c = r["levels"]["critical"]
    assert c["flagged"] == 3 and c["truly_within"] == 3
    assert c["recall"] == pytest.approx(2 / 3) and c["precision"] == pytest.approx(2 / 3)
    assert r["late_miss_rate"] == pytest.approx(1 / 3)              # rul=6 iken tahmin 40 gün: geç kalma
    assert r["critical_flags_within_warning"] == pytest.approx(1.0)  # tüm Kritik işaretler 30 gün içinde
    assert r["early_flag_true_days_median"] == 20


def test_unknown_engines_are_ignored_and_tempo_converts_flights_to_days():
    oof = pd.DataFrame({"engine_id": ["A", "B"], "rul": [14, 1], "rul_low": [10, 1]})
    r = alert_accuracy(oof, {"A": 2.0}, 7, 30)                       # 2 uçuş/gün: 10 uçuş = 5 gün
    assert r["engines"] == 1 and r["levels"]["critical"]["flagged"] == 1
    assert r["levels"]["critical"]["truly_within"] == 1              # 14 uçuş = 7 gün


def test_lead_time_uses_each_engines_first_critical_flag():
    # A: ilk Kritik işaret 3. uçuşta, gerçek kalan 12 uçuş; B: hiç işaretlenmiyor (kaçırıldı)
    oof = pd.DataFrame({"engine_id": ["A"] * 4 + ["B"] * 2, "cycle": [1, 2, 3, 4, 1, 2],
                        "rul": [20, 15, 12, 5, 9, 2], "rul_low": [30, 25, 6, 1, 40, 35]})
    lt = alert_accuracy(oof, {"A": 1.0, "B": 1.0}, 7, 30)["lead_time"]
    assert lt["engines_flagged"] == 1 and lt["engines_missed"] == 1
    assert lt["mean_flights"] == 12 and lt["mean_days"] == 12


def test_early_alarms_count_critical_flags_far_from_removal():
    # pencere 7 gün, sınır 14 gün: rul 20 iken Kritik işaret erken alarm, rul 10 iken değil
    oof = pd.DataFrame({"engine_id": ["A"] * 4, "cycle": [1, 2, 3, 4], "rul": [20, 10, 30, 3], "rul_low": [5, 5, 40, 1]})
    ea = alert_accuracy(oof, {"A": 1.0}, 7, 30)["early_alarms"]
    assert ea["limit_days"] == 14 and ea["count"] == 1
    assert ea["per_1000_flights"] == pytest.approx(250.0)
