"""Sanal filo üretimi (simulated): config/fleet.toml + Faz 1 çıktılarından veritabanına yüklenecek tablolar.

Tüm rastgelelik tek seed'den gelir; aynı config aynı filoyu üretir.
Gerçek değerler (toplam ömür, gerçek arıza modu) sadece `engine_truth` tablosuna gider.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from nabiz import config
from nabiz.errors import NabizError

TABLES = ["base", "aircraft", "engine", "engine_installation", "engine_truth",
          "engine_flight", "prediction", "prediction_explanation", "module_kit", "fault_mode_kit"]


def validate_capacity(fleet: dict, pool_per_class: dict[int, int]) -> None:
    """Her üsün ihtiyaç duyduğu motor sayısı, o uçuş sınıfının havuzunu aşamaz."""
    per_ac = fleet["general"]["engines_per_aircraft"]
    for b in fleet["bases"]:
        need, have = b["aircraft"] * per_ac, pool_per_class.get(b["flight_class"], 0)
        if need > have:
            raise NabizError("fleet.capacity", base=b["id"], need=need, have=have, flight_class=b["flight_class"])


def serial_numbers(n: int, general: dict) -> list[str]:
    """Kurgusal, benzersiz motor seri numaraları. Ayrı rastgele akış: filonun geri kalanı değişmez."""
    rng = np.random.default_rng([general["seed"], 7])
    d = general["serial_digits"]
    nums = rng.choice(np.arange(10 ** (d - 1), 10 ** d), size=n, replace=False)
    return [f"{general['serial_prefix']}{x}" for x in nums]


def kits_for_mode(mode: str) -> list[str]:
    """Arıza modu -> gereken modül kitleri (ör. 'HPT+LPT' -> ['HPT', 'LPT'])."""
    return mode.split("+")


def build(fleet: dict | None = None) -> dict[str, pd.DataFrame]:
    fleet = fleet or config.load("fleet")
    ml = config.load("ml")
    out_cfg = fleet["output"]
    rng = np.random.default_rng(fleet["general"]["seed"])
    per_ac = fleet["general"]["engines_per_aircraft"]

    flights = pd.read_csv(config.path(ml["features"]["output_csv"]))
    oof = pd.read_csv(config.path("artifacts/oof_predictions.csv"))
    shap = pd.read_csv(config.path("artifacts/oof_shap_top5.csv"))

    eng = (flights.groupby("engine_id")
           .agg(source_subset=("subset", "first"), source_unit=("unit", "first"), flight_class=("fc", "first"),
                total_flights=("total_flights", "first"), true_fault_mode=("fault_mode", "first"))
           .reset_index().sort_values("engine_id", ignore_index=True))
    onset = flights[flights.hs == 0].groupby("engine_id")["cycle"].min()
    validate_capacity(fleet, eng.flight_class.value_counts().to_dict())

    # Üsler ve uçaklar
    bases = pd.DataFrame([{k: b[k] for k in ("id", "name", "flight_class", "aircraft", "sorties_per_week",
                                              "hours_per_sortie", "required_ready_fraction",
                                              "engine_change_bays", "technician_teams")}
                          for b in fleet["bases"]]).rename(columns={"id": "base_id", "aircraft": "aircraft_count"})
    aircraft = pd.DataFrame([{"aircraft_id": f"{b['id']}-{i:02d}", "base_id": b["id"]}
                             for b in fleet["bases"] for i in range(1, b["aircraft"] + 1)])

    # Motor dağıtımı: üsün uçuş sınıfındaki motorlar karıştırılır, ilkler takılır, kalanlar depoya
    lo, hi = fleet["snapshot"]["life_fraction_min"], fleet["snapshot"]["life_fraction_max"]
    rows, inst = [], []
    for b in fleet["bases"]:
        pool = eng[eng.flight_class == b["flight_class"]].reset_index(drop=True)
        order = rng.permutation(len(pool))
        n_inst = b["aircraft"] * per_ac
        for k, j in enumerate(order):
            e = pool.loc[j]
            installed = k < n_inst
            # Gün 0 konumu: ömrün [lo, hi] aralığında rastgele bir yeri (depo motorları yeni = 0)
            flown = int(np.clip(round(rng.uniform(lo, hi) * e.total_flights), 1, e.total_flights - 1)) if installed else 0
            rows.append({"engine_id": e.engine_id, "source_subset": e.source_subset, "source_unit": int(e.source_unit),
                         "flight_class": int(e.flight_class), "base_id": b["id"],
                         "location": "installed" if installed else "depot", "flights_flown_day0": flown})
            if installed:
                inst.append({"engine_id": e.engine_id, "aircraft_id": f"{b['id']}-{k // per_ac + 1:02d}",
                             "position": k % per_ac + 1})
    engine = pd.DataFrame(rows).sort_values("engine_id", ignore_index=True)
    engine.insert(1, "serial_number", serial_numbers(len(engine), fleet["general"]))
    installation = pd.DataFrame(inst).sort_values(["aircraft_id", "position"], ignore_index=True)

    truth = eng[["engine_id", "true_fault_mode", "total_flights"]].assign(
        degradation_onset_flight=lambda d: d.engine_id.map(onset).astype("Int64"))

    # Uçuş trendleri ve tahminler (out-of-fold, D-019)
    eflight = flights[["engine_id", "cycle"] + out_cfg["trend_columns"]].rename(columns={"cycle": "flight_no"})
    pmap = {f"p_{k}": v for k, v in out_cfg["fault_mode_columns"].items()}
    pcols = list(pmap)
    pred = oof[["engine_id", "cycle", "fold", "rul_low", "rul_mid", "rul_high", "rul_low_05", "rul_high_95"] + pcols].rename(
        columns={"cycle": "flight_no", "fold": "cv_fold", **pmap})
    probs = oof[pcols].to_numpy()
    pred["predicted_fault_mode"] = np.array([c[2:] for c in pcols])[probs.argmax(1)]
    pred["predicted_fault_prob"] = probs.max(1)
    expl = shap.rename(columns={"cycle": "flight_no"})

    kits = pd.DataFrame([{"kit_id": k, **v} for k, v in fleet["modules"].items()])
    fmk = pd.DataFrame([{"fault_mode": m, "kit_id": k} for m in out_cfg["fault_mode_columns"] for k in kits_for_mode(m)])

    return {"base": bases, "aircraft": aircraft, "engine": engine, "engine_installation": installation,
            "engine_truth": truth, "engine_flight": eflight, "prediction": pred,
            "prediction_explanation": expl, "module_kit": kits, "fault_mode_kit": fmk}


def write(tables: dict[str, pd.DataFrame]) -> None:
    out = config.path(config.load("fleet")["output"]["dir"])
    out.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        tables[name].to_csv(out / f"{name}.csv", index=False)
