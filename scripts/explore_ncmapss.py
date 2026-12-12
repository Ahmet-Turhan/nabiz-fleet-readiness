"""N-CMAPSS keşifsel inceleme: uçuş başına özet, arıza modu, sağlık durumu, sensör-RUL ilişkisi.

Kullanım:
    python scripts/explore_ncmapss.py data/raw/ncmapss/N-CMAPSS_DS02-006.h5
"""
from __future__ import annotations

import sys

import h5py
import numpy as np
import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def load(path: str) -> pd.DataFrame:
    frames = []
    with h5py.File(path, "r") as f:
        var = lambda g: [v.decode() for v in np.array(f[g])]
        cols = var("W_var") + var("X_s_var") + var("T_var") + var("A_var")
        for split in ("dev", "test"):
            arr = np.hstack([np.array(f[f"{g}_{split}"]) for g in ("W", "X_s", "T", "A")])
            df = pd.DataFrame(arr, columns=cols)
            df["RUL"] = np.array(f[f"Y_{split}"]).ravel()
            df["split"] = split
            frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    for c in ("unit", "cycle", "Fc", "hs"):
        df[c] = df[c].astype(int)
    return df


def main(path: str) -> None:
    df = load(path)
    w_cols = ["alt", "Mach", "TRA", "T2"]
    s_cols = ["T24", "T30", "T48", "T50", "P15", "P2", "P21", "P24", "Ps30", "P40", "P50", "Nf", "Nc", "Wf"]
    t_cols = [c for c in df.columns if c.endswith("_mod")]

    print("== NaN count:", int(df.isna().sum().sum()))

    # Uçuş başına satır sayısı -> kayıt sıklığı ipucu
    per_flight = df.groupby(["split", "unit", "cycle"]).agg(rows=("alt", "size"), alt_max=("alt", "max"), Fc=("Fc", "first"))
    print("\n== Rows per flight by flight class")
    print(per_flight.groupby("Fc")["rows"].describe()[["count", "mean", "min", "max"]].round(0))
    print("\n== Max altitude per flight by class (ft)")
    print(per_flight.groupby("Fc")["alt_max"].describe()[["mean", "min", "max"]].round(0))

    # Motor bazında özet: Fc, ömür, hs geçişi, arızalı modüller
    print("\n== Per unit")
    rows = []
    for (split, u), g in df.groupby(["split", "unit"]):
        last = g.iloc[-1]
        abn = g.loc[g.hs == 0, "cycle"]
        changed = [c for c in t_cols if abs(last[c]) > 1e-6]
        rows.append({
            "split": split, "unit": u, "Fc": sorted(g.Fc.unique().tolist()),
            "flights": g.cycle.max(), "hs0_from_cycle": int(abn.min()) if len(abn) else None,
            "faulty_params(end)": ", ".join(f"{c}={last[c]:.4f}" for c in changed),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # Uçuş başına sensör ortalaması ile RUL arasındaki Spearman korelasyonu (sadece seyir, yüksek irtifa)
    cruise = df[df.alt > df.groupby(["unit", "cycle"]).alt.transform("max") * 0.9]
    fl = cruise.groupby(["unit", "cycle"])[s_cols + w_cols + ["RUL"]].mean()
    # Spearman = sıralar üzerinden Pearson (scipy gerektirmez)
    ranked = fl.rank()
    corr = ranked[s_cols].corrwith(ranked["RUL"]).sort_values()
    print("\n== Spearman corr (cruise-mean sensor vs RUL), all units")
    print(corr.round(3).to_string())

    print("\n== RUL at first and last cycle per unit (check: last == 0)")
    print(df.groupby("unit").RUL.agg(["max", "min"]).T.to_string())


if __name__ == "__main__":
    main(sys.argv[1])
