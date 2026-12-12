"""Uçuş başına özellik tablosunu üretir: python scripts/build_features.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz.ml.features import build  # noqa: E402

t0 = time.time()
df = build()
print(f"rows={len(df):,} engines={df.engine_id.nunique()} cols={df.shape[1]} time={time.time() - t0:.0f}s")
print(df.groupby("fault_mode").engine_id.nunique())
