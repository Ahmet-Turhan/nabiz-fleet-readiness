"""Literatür kontrolleri (ürünün parçası değil):
1. N-CMAPSS DS02, resmi ayrım (dev 2,5,10,16,18,20 / test 11,14,15) – aynı özellik hattı ve XGBoost.
2. C-MAPSS FD001 – XGBoost, RUL üst sınırı 125, test motorlarının son döngüsü.
Kullanım: python scripts/literature_checks.py
"""
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.ml import features, rul  # noqa: E402

SEED = config.load("ml")["split"]["seed"]
CMAPSS_URL = "https://zenodo.org/records/15346912/files/CMAPSSData.zip?download=1"
results = {}

# 1) DS02
cfg = config.load("ml")["features"]
models = features.fit_normalizer(cfg, subsets=["DS02-006"])
ds02 = rul.add_history_features(features.flight_table(models, cfg, subsets=["DS02-006"]))
feats = rul.feature_columns(ds02)
tr, te = ds02[ds02.split == "dev"], ds02[ds02.split == "test"]
p = rul.xgb_point(tr[feats], tr["rul"].to_numpy(), SEED).predict(te[feats])
results["ds02_official_split_xgb"] = rul.point_metrics(te["rul"].to_numpy(), p)
results["ds02_per_unit_rmse"] = {int(u): float(np.sqrt(np.mean((p[m] - te["rul"].to_numpy()[m]) ** 2)))
                                 for u in te.unit.unique() for m in [te.unit.to_numpy() == u]}
print("DS02:", results["ds02_official_split_xgb"], results["ds02_per_unit_rmse"])

# 2) C-MAPSS FD001
raw = config.path("data/raw/cmapss")
if not (raw / "train_FD001.txt").exists():
    raw.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(CMAPSS_URL) as r:
        zipfile.ZipFile(io.BytesIO(r.read())).extractall(raw)
    nested = list(raw.rglob("train_FD001.txt"))[0].parent
    if nested != raw:
        for f in nested.iterdir():
            f.replace(raw / f.name)

cols = ["unit", "cycle", "os1", "os2", "os3"] + [f"s{i}" for i in range(1, 22)]
read = lambda n: pd.read_csv(raw / n, sep=r"\s+", header=None, names=cols)
train, test = read("train_FD001.txt"), read("test_FD001.txt")
rul_test = pd.read_csv(raw / "RUL_FD001.txt", header=None)[0].to_numpy()
sensors = [c for c in cols[5:] if train[c].std() > 1e-4]  # sabit sensörler atılır


def fe(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby("unit")[sensors]
    out = d[["unit", "cycle"] + sensors].copy()
    for w in (5, 15):
        out = out.join(g.rolling(w, min_periods=1).mean().reset_index(level=0, drop=True).add_suffix(f"_m{w}"))
    return out


train["rul"] = (train.groupby("unit")["cycle"].transform("max") - train["cycle"]).clip(upper=125)
ftr, fte = fe(train), fe(test)
fcols = [c for c in ftr.columns if c != "unit"]
m = rul.xgb_point(ftr[fcols], train["rul"].to_numpy(), SEED)
last = fte.groupby("unit").tail(1)
p = m.predict(last[fcols])
results["cmapss_fd001_xgb_cap125"] = rul.point_metrics(np.minimum(rul_test, 125), p)
results["cmapss_fd001_xgb_cap125"]["nasa_score_sum"] = float(
    np.sum(np.where(p - rul_test < 0, np.exp(-(p - rul_test) / 13) - 1, np.exp((p - rul_test) / 10) - 1)))
print("FD001:", results["cmapss_fd001_xgb_cap125"])

mp = config.path("artifacts/metrics.json")
mm = json.loads(mp.read_text())
mm["literature_checks"] = results
mp.write_text(json.dumps(mm, indent=2))
