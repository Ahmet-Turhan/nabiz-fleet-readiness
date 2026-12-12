"""Tüm N-CMAPSS dosyalarında motor bazında özet: split, uçuş sınıfı, ömür, arızalı modüller.

Sadece A ve T gruplarını okur (hafif). Kullanım:
    python scripts/summarize_ncmapss.py data/raw/ncmapss
"""
from __future__ import annotations

import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

MODULES = ["fan", "LPC", "HPC", "HPT", "LPT"]


def summarize(path: Path) -> list[dict]:
    rows = []
    with h5py.File(path, "r") as f:
        t_var = [v.decode() for v in np.array(f["T_var"])]
        for split in ("dev", "test"):
            a, t = np.array(f[f"A_{split}"]), np.array(f[f"T_{split}"])
            for u in np.unique(a[:, 0]).astype(int):
                m = a[:, 0] == u
                last = t[m][-1]
                # Sonda sıfırdan farklı olan parametrelerin modülleri = arıza modu
                faulty = sorted({t_var[i].split("_")[0] for i in np.flatnonzero(np.abs(last) > 1e-6)},
                                key=lambda x: [s.lower() for s in MODULES].index(x.lower()))
                rows.append({
                    "file": path.stem.replace("N-CMAPSS_", ""), "split": split, "unit": u,
                    "Fc": int(a[m, 2][0]), "flights": int(a[m, 1].max()),
                    "fault": "+".join(faulty),
                })
    return rows


def main(folder: str) -> None:
    rows = []
    for p in sorted(Path(folder).glob("*.h5")):
        try:
            rows += summarize(p)
        except (OSError, RuntimeError) as e:
            # Bozuk dosya (ör. DS08d kaynakta kesik) atlanır, raporlanır
            print(f"SKIPPED {p.name}: {e}")
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    print("\n== Units per file/split")
    print(df.pivot_table(index="file", columns="split", values="unit", aggfunc="count", fill_value=0))
    print("\n== Units per fault mode")
    print(df.groupby("fault").unit.count().sort_values(ascending=False))
    print("\n== Units per flight class")
    print(df.groupby("Fc").unit.count())
    print("\n== Engine life (flights)")
    print(df.flights.describe().round(1))
    print(f"\nTOTAL UNITS: {len(df)}")


if __name__ == "__main__":
    main(sys.argv[1])
