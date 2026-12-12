"""LSTM'i XGBoost ile aynı katlarda karşılaştırır: python scripts/compare_lstm.py"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.ml import lstm, rul  # noqa: E402

t0 = time.time()
ml = config.load("ml")
flights = pd.read_csv(config.path(ml["features"]["output_csv"]))
folds = pd.read_csv(config.path("artifacts/folds.csv"), index_col=0)["fold"]
df = flights.merge(folds.rename("fold"), left_on="engine_id", right_index=True)
feats = rul.feature_columns(df)  # geçmiş penceresini LSTM kendisi görür, kayan özellik eklenmez

pred = []
for k in sorted(df.fold.unique()):
    pred.append(lstm.fit_predict(df[df.fold != k], df[df.fold == k], feats, seed=ml["split"]["seed"]))
    print(f"fold {k} done ({time.time() - t0:.0f}s)")
pred = pd.concat(pred).loc[df.index]
y = df["rul"].to_numpy()
res = {"oof": rul.point_metrics(y, pred.to_numpy()),
       "oof_last20": rul.point_metrics(y[y <= 20], pred.to_numpy()[y <= 20]),
       "seconds": round(time.time() - t0)}
metrics_path = config.path("artifacts/metrics.json")
m = json.loads(metrics_path.read_text())
m["lstm"] = res
metrics_path.write_text(json.dumps(m, indent=2))
print(json.dumps(res, indent=1))
