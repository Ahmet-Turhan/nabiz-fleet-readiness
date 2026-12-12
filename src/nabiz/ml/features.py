"""Ham N-CMAPSS verisinden uçuş başına özellik tablosu üretir.

Adımlar:
1. Normalizasyon modeli: her sensör için W (irtifa, Mach, gaz kolu, giriş sıcaklığı) -> sensör değeri.
   Sadece her motorun ilk `baseline_flights` uçuşuyla (sağlıklı kabul) eğitilir; simülasyon etiketi (hs) kullanılmaz.
2. Kalıntı (residual) = ölçülen - beklenen. Motorun kendi referans ortalaması çıkarılır (üretim farkı).
3. Uçuş başına özet: kalıntıların ortalaması/std'si (tüm uçuş ve seyir), uçuş koşulu özetleri, etiketler.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

import h5py
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from nabiz import config

MODULE_ORDER = ["fan", "LPC", "HPC", "HPT", "LPT"]


@dataclass
class EngineData:
    engine_id: str
    subset: str
    split: str
    unit: int
    cycle: np.ndarray      # (n,)
    fc: int
    w: np.ndarray          # (n, 4)
    xs: np.ndarray         # (n, 14)
    rul: np.ndarray        # (n,)
    hs: np.ndarray         # (n,)
    fault_mode: str
    rows_per_flight: dict  # tam çözünürlükte uçuş başına satır sayısı


def fault_mode_from_t(t_last: np.ndarray, t_var: list[str]) -> str:
    """Ömür sonunda sıfırdan farklı sağlık parametrelerinden arıza modunu çıkarır (sadece etiket için)."""
    mods = {t_var[i].split("_")[0] for i in np.flatnonzero(np.abs(t_last) > 1e-6)}
    order = [m.lower() for m in MODULE_ORDER]
    return "+".join(sorted(mods, key=lambda m: order.index(m.lower()))) or "none"


def iter_engines(stride: int = 1, max_cycle: int | None = None,
                 subsets: list[str] | None = None) -> Iterator[EngineData]:
    """Havuzdaki her motoru sırayla döndürür. `stride` ile satır seyreltme, `max_cycle` ile uçuş sınırı."""
    subsets = subsets or config.load("fleet")["engine_pool"]["subsets"]
    raw_dir = config.path(config.load("data")["ncmapss"]["raw_dir"])
    for subset in subsets:
        with h5py.File(raw_dir / f"N-CMAPSS_{subset}.h5", "r") as f:
            t_var = [v.decode() for v in np.array(f["T_var"])]
            for split in ("dev", "test"):
                a = np.array(f[f"A_{split}"])
                w_all, xs_all = np.array(f[f"W_{split}"]), np.array(f[f"X_s_{split}"])
                y_all, t_all = np.array(f[f"Y_{split}"]).ravel(), np.array(f[f"T_{split}"])
                for u in np.unique(a[:, 0]).astype(int):
                    idx = np.flatnonzero(a[:, 0] == u)
                    cyc_full = a[idx, 1].astype(int)
                    rows_per_flight = dict(zip(*np.unique(cyc_full, return_counts=True)))
                    fault = fault_mode_from_t(t_all[idx[-1]], t_var)
                    keep = idx[::stride]
                    if max_cycle is not None:
                        keep = keep[a[keep, 1] <= max_cycle]
                    yield EngineData(
                        engine_id=f"{subset}_u{u}", subset=subset, split=split, unit=int(u),
                        cycle=a[keep, 1].astype(int), fc=int(a[idx[0], 2]),
                        w=w_all[keep], xs=xs_all[keep], rul=y_all[keep], hs=a[keep, 3].astype(int),
                        fault_mode=fault, rows_per_flight={int(k): int(v) for k, v in rows_per_flight.items()},
                    )


def fit_normalizer(cfg: dict, subsets: list[str] | None = None) -> list[HistGradientBoostingRegressor]:
    """Sağlıklı referans uçuşlarından W -> sensör modellerini eğitir (sensör başına bir model)."""
    k = cfg["baseline_flights"]
    w_parts, x_parts = [], []
    for e in iter_engines(stride=cfg["normalizer_train_stride"], max_cycle=k, subsets=subsets):
        w_parts.append(e.w)
        x_parts.append(e.xs)
    w, xs = np.vstack(w_parts), np.vstack(x_parts)
    models = []
    for j in range(xs.shape[1]):
        m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.1, random_state=0)
        m.fit(w, xs[:, j])
        models.append(m)
    return models


def residuals(models: list, w: np.ndarray, xs: np.ndarray) -> np.ndarray:
    pred = np.column_stack([m.predict(w) for m in models])
    return xs - pred


def flight_table(models: list, cfg: dict, subsets: list[str] | None = None) -> pd.DataFrame:
    """Her motor ve uçuş için tek satırlık özellik tablosu."""
    sensors, k = cfg["sensor_cols"], cfg["baseline_flights"]
    frac = cfg["cruise_alt_fraction"]
    rows = []
    for e in iter_engines(stride=cfg["feature_stride"], subsets=subsets):
        r = residuals(models, e.w, e.xs)
        r -= r[e.cycle <= k].mean(axis=0)  # motorun kendi referansı
        df = pd.DataFrame(r, columns=sensors)
        df["cycle"], df["alt"] = e.cycle, e.w[:, 0]
        cruise = df["alt"] > df.groupby("cycle")["alt"].transform("max") * frac
        agg_all = df.groupby("cycle")[sensors].agg(["mean", "std"])
        agg_all.columns = [f"r_{s}_{stat}" for s, stat in agg_all.columns]
        agg_cr = df[cruise].groupby("cycle")[sensors].mean().add_prefix("rc_").add_suffix("_mean")
        wdf = pd.DataFrame(e.w, columns=cfg["w_cols"]).assign(cycle=e.cycle)
        wagg = wdf.groupby("cycle").agg(alt_max=("alt", "max"), mach_mean=("Mach", "mean"),
                                        tra_mean=("TRA", "mean"), t2_mean=("T2", "mean"))
        lab = pd.DataFrame({"cycle": e.cycle, "rul": e.rul, "hs": e.hs}).groupby("cycle").agg(
            rul=("rul", "max"), hs=("hs", "min"))
        out = agg_all.join(agg_cr).join(wagg).join(lab).reset_index()
        out.insert(0, "engine_id", e.engine_id)
        out.insert(1, "subset", e.subset)
        out.insert(2, "split", e.split)
        out.insert(3, "unit", e.unit)
        out.insert(4, "fc", e.fc)
        out["n_rows"] = out["cycle"].map(e.rows_per_flight)
        out["fault_mode"] = e.fault_mode
        out["total_flights"] = int(e.cycle.max())
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def build() -> pd.DataFrame:
    cfg = config.load("ml")["features"]
    models = fit_normalizer(cfg)
    norm_path = config.path(cfg["normalizer_path"])
    norm_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(models, norm_path)
    table = flight_table(models, cfg)
    out = config.path(cfg["output_csv"])
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    return table
