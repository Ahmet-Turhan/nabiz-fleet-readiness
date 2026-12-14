"""Model özellik adlarını kullanıcıya okunur hale getirir (SHAP açıklamaları için)."""
from __future__ import annotations

import re

SENSORS = {
    "T24": "LPC outlet temperature", "T30": "HPC outlet temperature", "T48": "HPT outlet temperature",
    "T50": "exhaust gas temperature (EGT)", "P15": "bypass duct pressure", "P2": "fan inlet pressure",
    "P21": "fan outlet pressure", "P24": "LPC outlet pressure", "Ps30": "HPC outlet static pressure",
    "P40": "burner outlet pressure", "P50": "LPT outlet pressure", "Nf": "fan speed", "Nc": "core speed",
    "Wf": "fuel flow",
}
PLAIN = {"cycle": "flights flown", "fc": "flight class", "n_rows": "flight length", "alt_max": "max altitude",
         "mach_mean": "mean Mach", "tra_mean": "mean throttle", "t2_mean": "mean inlet temperature"}
_PAT = re.compile(r"^(rc|r)_([A-Za-z0-9]+)_(mean|std)(?:_(roll5|roll10|slope10))?$")
_WINDOW = {None: "this flight", "roll5": "last 5 flights", "roll10": "last 10 flights", "slope10": "trend over 10 flights"}


def parts(feature: str) -> dict:
    """Arayüzün kendi dilinde etiket kurması için: ör. r_T50_mean_roll5 ->
    {"kind": "sensor", "code": "T50", "stat": "mean", "cruise": false, "window": "roll5"}."""
    if feature in PLAIN:
        return {"kind": "plain", "code": feature}
    m = _PAT.match(feature)
    if not m:
        return {"kind": "unknown", "code": feature}
    kind, sensor, stat, window = m.groups()
    return {"kind": "sensor", "code": sensor, "stat": stat, "cruise": kind == "rc", "window": window}


def describe(feature: str) -> str:
    """ör. r_T50_mean_roll5 -> 'exhaust gas temperature (EGT) deviation, last 5 flights'."""
    if feature in PLAIN:
        return PLAIN[feature]
    m = _PAT.match(feature)
    if not m:
        return feature
    kind, sensor, stat, window = m.groups()
    name = SENSORS.get(sensor, sensor)
    what = "deviation" if stat == "mean" else "variability"
    where = " in cruise" if kind == "rc" else ""
    return f"{name} {what}{where}, {_WINDOW[window]}"
