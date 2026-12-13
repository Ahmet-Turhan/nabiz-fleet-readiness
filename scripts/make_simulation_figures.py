"""simulation_report.md grafikleri: python scripts/make_simulation_figures.py -> docs/figures/"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nabiz import config  # noqa: E402

out = config.path("docs/figures")
plt.rcParams.update({"figure.dpi": 120, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
LABEL = {"rule_based": "rule-based (reactive kit orders)", "optimized": "optimized + predictive kit orders"}

# 1) Stok yatırımı ve hazırlık
s = pd.read_csv(config.path("artifacts/service_level_results.csv"))
s = s[s.lead_time_factor == 1.0]
g = s.groupby(["policy", "service_level"])[["base_stock_value", "readiness_mean", "kit_wait_mean"]].mean().reset_index()
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
for p, d in g.groupby("policy"):
    ax[0].plot(d.base_stock_value, d.readiness_mean * 100, marker="o", label=LABEL[p])
    ax[1].plot(d.base_stock_value, d.kit_wait_mean, marker="o", label=LABEL[p])
    for _, r in d.iterrows():
        ax[0].annotate(f"{r.service_level:.0%}", (r.base_stock_value, r.readiness_mean * 100), fontsize=7,
                       textcoords="offset points", xytext=(3, -9))
ax[0].set_xlabel("kit stock investment (relative units)")
ax[0].set_ylabel("engine-related readiness (%)")
ax[0].set_title("Readiness vs kit stock (labels: service level)")
ax[1].set_xlabel("kit stock investment (relative units)")
ax[1].set_ylabel("mean kit wait per overhaul (days)")
ax[1].set_title("Kit waiting vs kit stock")
ax[0].legend(frameon=False, fontsize=7)
fig.tight_layout()
fig.savefig(out / "stock_vs_readiness.png")

# 2) Senaryolarda maliyet farkı (politika - kural tabanlı), seed bazında eşleştirilmiş
d = pd.read_csv(config.path("artifacts/scenario_results.csv"))
rows = []
for sc, x in d.groupby("scenario", sort=False):
    p = x.pivot(index="seed", columns="policy", values="total_cost")
    for pol in ("rule_based_preorder", "optimized_no_preorder", "optimized"):
        diff = (p[pol] - p.rule_based) / p.rule_based * 100
        rows.append({"scenario": sc, "policy": pol, "mean": diff.mean(), "ci": 2.045 * diff.std() / len(diff) ** 0.5})
r = pd.DataFrame(rows)
fig, ax = plt.subplots(figsize=(8, 3.8))
scen = list(dict.fromkeys(r.scenario))
for i, pol in enumerate(("rule_based_preorder", "optimized_no_preorder", "optimized")):
    z = r[r.policy == pol].set_index("scenario").loc[scen]
    ax.barh([j + (i - 1) * 0.27 for j in range(len(scen))], z["mean"], height=0.27, xerr=z["ci"], label=pol)
ax.axvline(0, color="black", lw=0.8)
ax.set_yticks(range(len(scen)), scen)
ax.invert_yaxis()
ax.set_xlabel("total cost vs rule-based (%), paired by seed, 95% CI")
ax.legend(frameon=False, fontsize=7)
fig.tight_layout()
fig.savefig(out / "policy_cost_by_scenario.png")
print("ok")
