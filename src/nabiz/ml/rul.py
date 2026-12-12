"""Kalan ömür (RUL) modelleri: baseline'lar, XGBoost, quantile + conformal aralık, metrikler."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

ID_COLS = ["engine_id", "subset", "split", "unit", "fold"]
LABEL_COLS = ["rul", "hs", "fault_mode", "total_flights"]
ROLL_WINDOWS = (5, 10)


# ---------- Özellikler ----------

def add_history_features(df: pd.DataFrame) -> pd.DataFrame:
    """Sadece geçmiş uçuşları kullanan (nedensel) kayan ortalama ve eğim özellikleri."""
    df = df.sort_values(["engine_id", "cycle"]).copy()
    base = [c for c in df.columns if c.startswith("rc_") or (c.startswith("r_") and c.endswith("_mean"))]
    g = df.groupby("engine_id", sort=False)
    new = {}
    for w in ROLL_WINDOWS:
        roll = g[base].rolling(w, min_periods=1).mean().reset_index(level=0, drop=True)
        new.update({f"{c}_roll{w}": roll[c] for c in base})
    # Eğim: son 10 uçuştaki değişim / uçuş sayısı
    lag = g[base].shift(10)
    for c in base:
        new[f"{c}_slope10"] = (df[c] - lag[c]) / 10.0
    return pd.concat([df, pd.DataFrame(new, index=df.index)], axis=1)


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in ID_COLS + LABEL_COLS]


# ---------- Metrikler ----------

def nasa_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """NASA puanlama: geç tahmin (pred > true) erken tahminden daha çok cezalanır. Ortalama olarak verilir."""
    d = y_pred - y_true
    s = np.where(d < 0, np.exp(-d / 13.0) - 1, np.exp(d / 10.0) - 1)
    return float(np.mean(s))


def point_metrics(y: np.ndarray, p: np.ndarray) -> dict:
    return {
        "rmse": float(np.sqrt(np.mean((p - y) ** 2))),
        "mae": float(np.mean(np.abs(p - y))),
        "nasa_score": nasa_score(y, p),
    }


def interval_metrics(y: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> dict:
    return {"coverage": float(np.mean((y >= lo) & (y <= hi))), "mean_width": float(np.mean(hi - lo))}


# ---------- Modeller ----------

def age_baseline(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """Sadece yaşa dayalı tahmin: ortalama ömür - uçulan uçuş (sensör kullanmaz)."""
    mean_life = train.groupby("engine_id")["total_flights"].first().mean()
    return np.clip(mean_life - test["cycle"].to_numpy(), 0, None)


def ridge_model(X: pd.DataFrame, y: np.ndarray):
    m = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    m.fit(X.fillna(0), y)
    return m


def xgb_point(X: pd.DataFrame, y: np.ndarray, seed: int) -> XGBRegressor:
    m = XGBRegressor(n_estimators=600, learning_rate=0.03, max_depth=5, subsample=0.8,
                     colsample_bytree=0.7, min_child_weight=5, random_state=seed, n_jobs=-1)
    m.fit(X, y)
    return m


def xgb_quantile(X: pd.DataFrame, y: np.ndarray, quantiles: list[float], seed: int) -> XGBRegressor:
    m = XGBRegressor(objective="reg:quantileerror", quantile_alpha=np.array(quantiles),
                     n_estimators=600, learning_rate=0.03, max_depth=5, subsample=0.8,
                     colsample_bytree=0.7, min_child_weight=5, random_state=seed, n_jobs=-1)
    m.fit(X, y)
    return m


def conformal_offset(y_cal: np.ndarray, lo_cal: np.ndarray, hi_cal: np.ndarray, coverage: float) -> float:
    """Conformalized quantile regression (CQR): aralığı hedef kapsama ulaşacak kadar genişletir/daraltır."""
    scores = np.maximum(lo_cal - y_cal, y_cal - hi_cal)
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)
    return float(np.quantile(scores, level, method="higher"))


def fit_predict_interval(train: pd.DataFrame, test: pd.DataFrame, feats: list[str], quantiles: list[float],
                         coverage: float, seed: int, cal_fraction: float = 0.25) -> pd.DataFrame:
    """Eğitim motorlarının bir kısmını kalibrasyona ayırır, quantile modeli kalan kısımla eğitir,
    CQR ile aralığı ayarlar, sonra test için [lo, mid, hi] döndürür."""
    rng = np.random.default_rng(seed)
    engines = train["engine_id"].unique()
    cal_eng = set(rng.choice(engines, size=max(1, int(len(engines) * cal_fraction)), replace=False))
    fit_df = train[~train["engine_id"].isin(cal_eng)]
    cal_df = train[train["engine_id"].isin(cal_eng)]
    m = xgb_quantile(fit_df[feats], fit_df["rul"].to_numpy(), quantiles, seed)
    q_cal = m.predict(cal_df[feats])
    off = conformal_offset(cal_df["rul"].to_numpy(), q_cal[:, 0], q_cal[:, -1], coverage)
    q = m.predict(test[feats])
    mid = np.clip(q[:, len(quantiles) // 2], 0, None)
    # Aralık sırası korunur: low <= mid <= high
    lo = np.clip(np.minimum(q[:, 0] - off, mid), 0, None)
    hi = np.maximum(q[:, -1] + off, mid)
    return pd.DataFrame({"rul_low": lo, "rul_mid": mid, "rul_high": hi}, index=test.index)
