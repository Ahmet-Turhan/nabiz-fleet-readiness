"""Faz 1 deneyleri: out-of-fold (5 kat) ve resmi dev/test ayrımında RUL + arıza modu modelleri.

Çıktılar:
  artifacts/metrics.json          tüm metrikler
  artifacts/oof_predictions.csv   filo için motor x uçuş tahminleri (her motor onu görmemiş modelden)
  artifacts/folds.csv             motor -> kat
Kullanım: python scripts/train_models.py
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.ml import fault, rul, splits  # noqa: E402

t0 = time.time()
ml = config.load("ml")
kpi = config.load("kpi")
seed, n_folds = ml["split"]["seed"], ml["split"]["n_folds"]
q_low = kpi["prediction"]["rul_lower_quantile"]
quantiles = [q_low, 0.5, 1 - q_low]
coverage = 1 - 2 * q_low

flights = pd.read_csv(config.path(ml["features"]["output_csv"]))
folds = splits.assign_folds(flights, n_folds, seed)
splits.check_no_leak(flights, folds)
df = rul.add_history_features(flights.merge(folds.rename("fold"), left_on="engine_id", right_index=True))
feats = rul.feature_columns(df)
print(f"flights={len(df):,} engines={df.engine_id.nunique()} features={len(feats)}")


def run_split(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    """Bir eğitim/test ayrımı için tüm modellerin test tahminleri."""
    out = pd.DataFrame(index=test.index)
    y = train["rul"].to_numpy()
    out["pred_age"] = rul.age_baseline(train, test)
    out["pred_ridge"] = rul.ridge_model(train[feats], y).predict(test[feats].fillna(0))
    out["pred_xgb"] = rul.xgb_point(train[feats], y, seed).predict(test[feats])
    out = out.join(rul.fit_predict_interval(train, test, feats, quantiles, coverage, seed))
    # Arıza modu: bozulma evresindeki uçuşlarla eğitilir (etiket sadece eğitimde)
    deg = train[train["hs"] == 0]
    clf, enc = fault.fit_classifier(deg[feats], deg["fault_mode"], seed)
    out = out.join(fault.predict_proba(clf, enc, test[feats]))
    return out


def summarize(pred: pd.DataFrame, truth: pd.DataFrame) -> dict:
    y = truth["rul"].to_numpy()
    res = {m: rul.point_metrics(y, pred[f"pred_{m}"].to_numpy()) for m in ("age", "ridge", "xgb")}
    res["xgb_quantile_mid"] = rul.point_metrics(y, pred["rul_mid"].to_numpy())
    res["interval"] = rul.interval_metrics(y, pred["rul_low"].to_numpy(), pred["rul_high"].to_numpy())
    res["interval"]["target_coverage"] = coverage
    late = pred["rul_low"].to_numpy() > y
    res["interval"]["low_bound_late_rate"] = float(np.mean(late))
    deg = truth["hs"] == 0
    pcols = [c for c in pred.columns if c.startswith("p_")]
    res["fault"] = fault.evaluate(truth.loc[deg, "fault_mode"], pred.loc[deg, pcols].fillna(0))
    # Bozulma başlangıcından sonraki uçuşa göre teşhis doğruluğu
    onset = truth[deg].groupby("engine_id")["cycle"].transform("min")
    since = (truth.loc[deg, "cycle"] - onset)
    classes = np.array([c[2:] for c in pcols])
    hit = classes[pred.loc[deg, pcols].fillna(0).to_numpy().argmax(1)] == truth.loc[deg, "fault_mode"].to_numpy()
    bins = pd.cut(since, [-1, 9, 19, 39, 1000], labels=["0-9", "10-19", "20-39", "40+"])
    res["fault"]["accuracy_by_flights_since_onset"] = pd.Series(hit).groupby(bins.to_numpy(), observed=True).mean().round(3).to_dict()
    # Uçuş sınıfına göre RUL hatası
    res["xgb_rmse_by_flight_class"] = {
        int(k): float(np.sqrt(np.mean((g["pred_xgb"] - truth.loc[g.index, "rul"]) ** 2)))
        for k, g in pred.join(truth[["fc"]]).groupby("fc")}
    return res


# 1) Out-of-fold
oof = []
for k in range(n_folds):
    tr, te = df[df.fold != k], df[df.fold == k]
    oof.append(run_split(tr, te))
    print(f"fold {k} done ({time.time() - t0:.0f}s)")
oof = pd.concat(oof).loc[df.index]
metrics = {"oof": summarize(oof, df)}

# 2) Resmi dev/test ayrımı (literatürle karşılaştırma için)
tr, te = df[df.split == "dev"], df[df.split == "test"]
off = run_split(tr, te)
metrics["official_split"] = summarize(off, te)
metrics["meta"] = {"n_features": len(feats), "quantiles": quantiles, "seed": seed, "n_folds": n_folds,
                   "engines": int(df.engine_id.nunique()), "flights": int(len(df))}

art = config.path("artifacts")
art.mkdir(exist_ok=True)
(art / "metrics.json").write_text(json.dumps(metrics, indent=2))
cols = ["engine_id", "cycle", "fold", "rul", "rul_low", "rul_mid", "rul_high"] + [c for c in oof.columns if c.startswith("p_")]
df.join(oof)[cols].to_csv(art / "oof_predictions.csv", index=False)
folds.to_csv(art / "folds.csv")
print(json.dumps({k: {m: v for m, v in metrics[k].items() if m != "fault"} for k in ("oof", "official_split")}, indent=1))
print("fault oof:", {k: v for k, v in metrics["oof"]["fault"].items() if k != "confusion"})
print(f"total {time.time() - t0:.0f}s")
