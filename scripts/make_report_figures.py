"""model_report.md için grafikler: python scripts/make_report_figures.py -> docs/figures/*.png"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nabiz import config  # noqa: E402

out = config.path("docs/figures")
out.mkdir(parents=True, exist_ok=True)
oof = pd.read_csv(config.path("artifacts/oof_predictions.csv"))
m = json.loads(config.path("artifacts/metrics.json").read_text())
plt.rcParams.update({"figure.dpi": 120, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

# 1) Örnek motorlar: gerçek RUL, tahmin aralığı
engines = ["DS01-005_u7", "DS04_u3", "DS06_u9", "DS08a-009_u12"]
fig, axes = plt.subplots(1, 4, figsize=(13, 3), sharey=True)
for ax, e in zip(axes, engines):
    g = oof[oof.engine_id == e]
    ax.fill_between(g.cycle, g.rul_low, g.rul_high, alpha=0.25, color="tab:blue", label="80% interval")
    ax.plot(g.cycle, g.rul_mid, color="tab:blue", lw=1.2, label="median")
    ax.plot(g.cycle, g.rul_low, color="tab:blue", lw=0.8, ls="--", label="conservative bound")
    ax.plot(g.cycle, g.rul, color="black", lw=1.2, label="true RUL")
    ax.set_title(e)
    ax.set_xlabel("flight")
axes[0].set_ylabel("RUL (flights)")
axes[0].legend(fontsize=7, frameon=False)
fig.tight_layout()
fig.savefig(out / "rul_examples.png")

# 2) Gerçek RUL'a göre hata ve kapsama
oof["err"] = oof.rul_mid - oof.rul
oof["bucket"] = pd.cut(oof.rul, [-1, 10, 20, 40, 60, 100], labels=["0-10", "11-20", "21-40", "41-60", "61+"])
grp = oof.groupby("bucket", observed=True)
cov = grp.apply(lambda g: ((g.rul >= g.rul_low) & (g.rul <= g.rul_high)).mean(), include_groups=False)
mae = grp.err.apply(lambda s: s.abs().mean())
fig, ax = plt.subplots(1, 2, figsize=(9, 3))
ax[0].bar(mae.index.astype(str), mae.values, color="tab:blue")
ax[0].set_title("MAE by true RUL (flights)")
ax[1].bar(cov.index.astype(str), cov.values, color="tab:green")
ax[1].axhline(0.8, color="black", ls="--", lw=1)
ax[1].set_ylim(0, 1)
ax[1].set_title("Interval coverage by true RUL (target 0.8)")
fig.tight_layout()
fig.savefig(out / "error_coverage_by_rul.png")

# 3) Karışıklık matrisi (arıza modu)
f = m["oof"]["fault"]
cm = np.array(f["confusion"], dtype=float)
cmn = cm / cm.sum(axis=1, keepdims=True)
fig, ax = plt.subplots(figsize=(5.5, 4.5))
ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
lab = [l.replace("fan+LPC+HPC+HPT+LPT", "all 5") for l in f["labels"]]
ax.set_xticks(range(len(lab)), lab, rotation=45, ha="right")
ax.set_yticks(range(len(lab)), lab)
for i in range(len(lab)):
    for j in range(len(lab)):
        ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=7,
                color="white" if cmn[i, j] > 0.5 else "black")
ax.set_xlabel("predicted")
ax.set_ylabel("true")
ax.set_title(f"Fault mode, macro-F1 {f['macro_f1']:.2f} (out-of-fold)")
fig.tight_layout()
fig.savefig(out / "fault_confusion.png")

# 4) SHAP genel önem
s = pd.Series(m["oof"]["shap_global_top15"]).sort_values()
fig, ax = plt.subplots(figsize=(6, 4))
ax.barh(s.index, s.values, color="tab:blue")
ax.set_xlabel("mean |SHAP| (flights)")
ax.set_title("Global feature importance, XGBoost RUL")
fig.tight_layout()
fig.savefig(out / "shap_global.png")
print("figures written to", out)
