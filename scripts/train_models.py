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
from xgboost import DMatrix  # noqa: E402

SHAP_PARTS: list = []

t0 = time.time()
ml = config.load("ml")
kpi = config.load("kpi")
seed, n_folds = ml["split"]["seed"], ml["split"]["n_folds"]
q_low = kpi["prediction"]["rul_lower_quantile"]
quantiles = [q_low, 0.5, 1 - q_low]
coverage = 1 - 2 * q_low
q_alt = kpi["prediction"]["alt_lower_quantile"]
quantiles_alt = [q_alt, 0.5, 1 - q_alt]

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
    xgb = rul.xgb_point(train[feats], y, seed)
    out["pred_xgb"] = xgb.predict(test[feats])
    # TreeSHAP katkıları (XGBoost'un kendi tam hesabı): motor bazlı "neden" açıklaması
    contrib = xgb.get_booster().predict(DMatrix(test[feats]), pred_contribs=True)[:, :-1]
    SHAP_PARTS.append(pd.DataFrame(contrib, columns=feats, index=test.index))
    out = out.join(rul.fit_predict_interval(train, test, feats, quantiles, coverage, seed))
    # Daha temkinli ikinci aralık (D-035): sadece uçları saklanır
    alt = rul.fit_predict_interval(train, test, feats, quantiles_alt, 1 - 2 * q_alt, seed)
    out["rul_low_05"], out["rul_high_95"] = alt["rul_low"], alt["rul_high"]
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
    # Bakım kararı için önemli bölge: gerçek kalan ömür <= 20 uçuş
    late_zone = y <= 20
    res["xgb_last20"] = rul.point_metrics(y[late_zone], pred["pred_xgb"].to_numpy()[late_zone])
    res["interval_last20"] = rul.interval_metrics(y[late_zone], pred["rul_low"].to_numpy()[late_zone], pred["rul_high"].to_numpy()[late_zone])
    res["interval_90"] = rul.interval_metrics(y, pred["rul_low_05"].to_numpy(), pred["rul_high_95"].to_numpy())
    res["interval_90"]["target_coverage"] = 1 - 2 * q_alt
    res["interval_90"]["low_bound_late_rate"] = float(np.mean(pred["rul_low_05"].to_numpy() > y))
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
shap_oof = pd.concat(SHAP_PARTS).loc[df.index]
SHAP_PARTS.clear()
metrics = {"oof": summarize(oof, df)}

# 2) Resmi dev/test ayrımı (literatürle karşılaştırma için)
tr, te = df[df.split == "dev"], df[df.split == "test"]
off = run_split(tr, te)
metrics["official_split"] = summarize(off, te)
metrics["meta"] = {"n_features": len(feats), "quantiles": quantiles, "seed": seed, "n_folds": n_folds,
                   "engines": int(df.engine_id.nunique()), "flights": int(len(df))}

art = config.path("artifacts")
art.mkdir(exist_ok=True)
# Diğer scriptlerin yazdığı sonuçlar korunur (LSTM, literatür kontrolleri)
_prev = json.loads((art / "metrics.json").read_text()) if (art / "metrics.json").exists() else {}
for _k in ("lstm", "literature_checks"):
    if _k in _prev:
        metrics[_k] = _prev[_k]
(art / "metrics.json").write_text(json.dumps(metrics, indent=2))
cols = ["engine_id", "cycle", "fold", "rul", "rul_low", "rul_mid", "rul_high", "rul_low_05", "rul_high_95"] + [c for c in oof.columns if c.startswith("p_")]
df.join(oof)[cols].to_csv(art / "oof_predictions.csv", index=False)
folds.to_csv(art / "folds.csv")
# SHAP: genel önem + her uçuş için en etkili 5 özellik
metrics["oof"]["shap_global_top15"] = shap_oof.abs().mean().sort_values(ascending=False).head(15).round(3).to_dict()
(art / "metrics.json").write_text(json.dumps(metrics, indent=2))
top = []
for i, row in zip(df.index, np.abs(shap_oof.to_numpy()).argsort(1)[:, ::-1][:, :5]):
    for rank, j in enumerate(row, 1):
        top.append((df.at[i, "engine_id"], int(df.at[i, "cycle"]), rank, feats[j], float(shap_oof.iat[shap_oof.index.get_loc(i), j])))
pd.DataFrame(top, columns=["engine_id", "cycle", "rank", "feature", "shap_value"]).to_csv(art / "oof_shap_top5.csv", index=False)
shap_oof.assign(engine_id=df["engine_id"], cycle=df["cycle"]).to_csv(art / "oof_shap_full.csv", index=False)
print(json.dumps({k: {m: v for m, v in metrics[k].items() if m != "fault"} for k in ("oof", "official_split")}, indent=1))
print("fault oof:", {k: v for k, v in metrics["oof"]["fault"].items() if k != "confusion"})
print(f"total {time.time() - t0:.0f}s")

# 3) Son modeller: tüm 90 motorla eğitilip kaydedilir (yeni motor verisi için; filo OOF tahminlerini kullanır)
import joblib  # noqa: E402

final_point = rul.xgb_point(df[feats], df["rul"].to_numpy(), seed)
deg = df[df["hs"] == 0]
final_clf, final_enc = fault.fit_classifier(deg[feats], deg["fault_mode"], seed)
rng = np.random.default_rng(seed)
cal_eng = set(rng.choice(df.engine_id.unique(), size=int(df.engine_id.nunique() * 0.25), replace=False))
fit_df, cal_df = df[~df.engine_id.isin(cal_eng)], df[df.engine_id.isin(cal_eng)]
final_q = rul.xgb_quantile(fit_df[feats], fit_df["rul"].to_numpy(), quantiles, seed)
qc = final_q.predict(cal_df[feats])
final_off = rul.conformal_offset(cal_df["rul"].to_numpy(), qc[:, 0], qc[:, -1], coverage)
joblib.dump({"features": feats, "quantiles": quantiles, "conformal_offset": final_off,
             "rul_point": final_point, "rul_quantile": final_q,
             "fault_classifier": final_clf, "fault_labels": list(final_enc.classes_)},
            art / "models.joblib")
print("saved artifacts/models.joblib")
