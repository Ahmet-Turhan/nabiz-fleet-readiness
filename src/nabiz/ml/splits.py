"""Motor bazlı, uçuş profili farkında çapraz doğrulama katları.

Aynı uçuş koşulu dizisini paylaşan motorlar (ör. DS05 u8 ve DS06 u8) aynı gruba konur,
böylece bir profil hem eğitimde hem testte görünmez. Katlar arıza moduna göre dengelenir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

PROFILE_PREFIX = 20  # profil imzası için ilk N uçuşun satır sayıları


def profile_groups(flights: pd.DataFrame) -> pd.Series:
    """Motor -> profil grubu. İlk N uçuşun tam çözünürlük satır sayısı dizisi aynıysa aynı profil."""
    sig = (flights.sort_values(["engine_id", "cycle"])
           .groupby("engine_id")["n_rows"]
           .apply(lambda s: tuple(s.iloc[:PROFILE_PREFIX])))
    codes, _ = pd.factorize(sig)
    return pd.Series(codes, index=sig.index, name="profile_group")


def assign_folds(flights: pd.DataFrame, n_folds: int, seed: int) -> pd.Series:
    """Motor -> kat numarası (0..n_folds-1)."""
    eng = flights.groupby("engine_id").agg(fault_mode=("fault_mode", "first"))
    eng["group"] = profile_groups(flights)
    sgkf = StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=seed)
    fold = pd.Series(-1, index=eng.index, name="fold")
    for k, (_, test_idx) in enumerate(sgkf.split(eng, eng["fault_mode"], groups=eng["group"])):
        fold.iloc[test_idx] = k
    assert (fold >= 0).all()
    return fold


def check_no_leak(flights: pd.DataFrame, fold: pd.Series) -> None:
    """Bir motor veya profil grubu iki farklı katta olmamalı."""
    groups = profile_groups(flights)
    per_group = pd.DataFrame({"g": groups, "f": fold}).groupby("g")["f"].nunique()
    if (per_group > 1).any():
        raise AssertionError(f"profile groups split across folds: {per_group[per_group > 1].index.tolist()}")
    if not np.array_equal(np.sort(fold.index.unique()), np.sort(flights.engine_id.unique())):
        raise AssertionError("fold table does not cover all engines")
