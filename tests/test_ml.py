"""Faz 1 testleri: sızıntı, kat bütünlüğü, metrikler, conformal aralık, nedensel özellikler."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.ml import fault, rul, splits  # noqa: E402

FLIGHTS = config.path(config.load("ml")["features"]["output_csv"])
needs_data = pytest.mark.skipif(not FLIGHTS.exists(), reason="processed data not built")


def toy_flights(n_eng: int = 12, n_cyc: int = 30, shared_profile: tuple = (0, 1)) -> pd.DataFrame:
    """Küçük yapay uçuş tablosu; iki motor aynı uçuş profilini paylaşır."""
    rng = np.random.default_rng(0)
    rows = []
    modes = ["A", "B", "C"]
    for e in range(n_eng):
        prof = 100 if e in shared_profile else 200 + e
        for c in range(1, n_cyc + 1):
            rows.append({"engine_id": f"e{e}", "cycle": c, "n_rows": prof + c, "fault_mode": modes[e % 3],
                         "r_T48_mean": rng.normal() + c * 0.1, "rul": n_cyc - c, "hs": int(c < 10),
                         "total_flights": n_cyc})
    return pd.DataFrame(rows)


def test_shared_profile_engines_stay_in_same_fold():
    df = toy_flights()
    fold = splits.assign_folds(df, n_folds=3, seed=0)
    assert fold["e0"] == fold["e1"]
    splits.check_no_leak(df, fold)


def test_every_engine_in_exactly_one_fold():
    df = toy_flights()
    fold = splits.assign_folds(df, n_folds=3, seed=0)
    assert set(fold.index) == set(df.engine_id)
    assert fold.between(0, 2).all()


def test_history_features_are_causal():
    """Gelecek uçuşun değeri değişirse geçmiş uçuşların özellikleri değişmemeli."""
    df = toy_flights(n_eng=1)
    a = rul.add_history_features(df)
    df2 = df.copy()
    df2.loc[df2.cycle == 30, "r_T48_mean"] += 1000
    b = rul.add_history_features(df2)
    cols = [c for c in a.columns if "roll" in c or "slope" in c]
    pd.testing.assert_frame_equal(a.loc[a.cycle < 30, cols], b.loc[b.cycle < 30, cols])


def test_nasa_score_penalizes_late_more_than_early():
    y = np.array([50.0])
    assert rul.nasa_score(y, y + 10) > rul.nasa_score(y, y - 10)


def test_conformal_offset_reaches_target_coverage():
    rng = np.random.default_rng(1)
    y = rng.normal(size=2000)
    lo, hi = np.full(2000, -0.5), np.full(2000, 0.5)  # bilerek dar aralık
    off = rul.conformal_offset(y[:1000], lo[:1000], hi[:1000], coverage=0.8)
    cov = rul.interval_metrics(y[1000:], lo[1000:] - off, hi[1000:] + off)["coverage"]
    assert 0.75 <= cov <= 0.86


def test_fault_evaluate_perfect_prediction():
    y = pd.Series(["A", "B", "A"])
    proba = pd.DataFrame({"p_A": [0.9, 0.1, 0.8], "p_B": [0.1, 0.9, 0.2]})
    res = fault.evaluate(y, proba)
    assert res["macro_f1"] == 1.0


@needs_data
def test_real_data_folds_have_no_leak():
    df = pd.read_csv(FLIGHTS)
    ml = config.load("ml")["split"]
    fold = splits.assign_folds(df, ml["n_folds"], ml["seed"])
    splits.check_no_leak(df, fold)
    assert df.engine_id.nunique() == 90


@needs_data
def test_feature_table_excludes_ground_truth_health_params():
    """Sağlık parametreleri (T) ve sanal sensörler (X_v) özellik tablosunda olmamalı."""
    df = pd.read_csv(FLIGHTS)
    banned = ("_eff_mod", "_flow_mod", "SmFan", "SmLPC", "SmHPC", "W21", "W48", "phi")
    assert not [c for c in df.columns if any(b in c for b in banned)]
    assert "hs" not in rul.feature_columns(df) and "fault_mode" not in rul.feature_columns(df)
