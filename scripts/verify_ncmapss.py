"""İndirilen N-CMAPSS dosyasının yapısını makaleyle karşılaştırır (bütün veriyi belleğe almadan).

Kullanım:
    python scripts/verify_ncmapss.py data/raw/ncmapss/N-CMAPSS_DS02-006.h5
"""
from __future__ import annotations

import sys

import h5py
import numpy as np

# Makalede (Arias Chao et al. 2021) DS02 için verilen ayrım
EXPECTED = {
    "N-CMAPSS_DS02-006.h5": {"dev": [2, 5, 10, 16, 18, 20], "test": [11, 14, 15]},
}


def names(f: h5py.File, key: str) -> list[str]:
    return [v.decode() if isinstance(v, bytes) else str(v) for v in np.array(f[key]).ravel()]


def main(path: str) -> None:
    fname = path.replace("\\", "/").split("/")[-1]
    ok = True
    with h5py.File(path, "r") as f:
        print("Datasets:")
        for k in sorted(f.keys()):
            print(f"  {k:12s} {f[k].shape} {f[k].dtype}")

        a_vars = names(f, "A_var")
        print("\nVariables:")
        for g in ("W_var", "X_s_var", "X_v_var", "T_var", "A_var"):
            print(f"  {g}: {names(f, g)}")

        for split in ("dev", "test"):
            a = np.array(f[f"A_{split}"])
            units = sorted(np.unique(a[:, a_vars.index("unit")]).astype(int).tolist())
            fc = sorted(np.unique(a[:, a_vars.index("Fc")]).astype(int).tolist())
            hs = sorted(np.unique(a[:, a_vars.index("hs")]).astype(int).tolist())
            y = np.array(f[f"Y_{split}"]).ravel()
            print(f"\n[{split}] rows={len(a):,} units={units} Fc={fc} hs={hs} RUL range={y.min():.0f}–{y.max():.0f}")
            for u in units:
                m = a[:, a_vars.index("unit")] == u
                cycles = int(a[m, a_vars.index("cycle")].max())
                print(f"  unit {u:3d}: rows={m.sum():>9,}  flights={cycles}")
            exp = EXPECTED.get(fname, {}).get(split)
            if exp is not None:
                match = units == exp
                ok &= match
                print(f"  expected units {exp} -> {'OK' if match else 'MISMATCH'}")

    print("\nRESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1])
