"""Simülasyonun girdisi: sade veri sınıfları. Simülasyon N-CMAPSS'i bilmez, sadece bu sınıfları görür
(ileride başka projelerde yeniden kullanılabilsin diye)."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from nabiz.fleet import generate

# Karar katmanının kullanabileceği alt sınır sütunları (D-035)
BOUND_COLUMNS = {0.10: "rul_low", 0.05: "rul_low_05"}


@dataclass
class EngineTrack:
    """Bir motorun uçuş uçuş tahminleri (index = flight_no - 1) ve sadece olayları yürüten gerçek değerler."""
    engine_id: str
    base_id: str
    total_flights: int            # gerçek ömür: sadece arızayı tetiklemek ve K8 için
    true_fault_mode: str          # gerçek arıza modu: depoda hangi kitlerin gerektiği
    rul_low: np.ndarray           # seçilen temkinli alt sınır
    rul_mid: np.ndarray
    predicted_fault: list[str]

    def prediction_at(self, flown: int) -> tuple[float, float, str]:
        i = min(max(flown, 1), self.total_flights) - 1
        return float(self.rul_low[i]), float(self.rul_mid[i]), self.predicted_fault[i]


@dataclass
class Base:
    base_id: str
    aircraft: list[str]
    sorties_per_week: float
    required_ready_fraction: float
    capacity: int                 # aynı anda yapılabilecek motor değişimi = min(hangar, ekip)


@dataclass
class FleetData:
    bases: dict[str, Base]
    engines: dict[str, EngineTrack]
    installed: dict[str, list[str]]          # aircraft_id -> [motor pozisyon 1, motor pozisyon 2]
    flown_day0: dict[str, int]
    spares: dict[str, list[str]]             # base_id -> depo motorları
    kits: dict[str, dict]                    # kit_id -> {initial_stock, lead_time_days, kit_cost}
    fault_kits: dict[str, list[str]]         # arıza modu -> kitler
    maintenance: dict = field(default_factory=dict)
    costs: dict = field(default_factory=dict)


def from_fleet_config(fleet_cfg: dict, lower_quantile: float = 0.10, oracle: bool = False) -> FleetData:
    """Filo config'inden simülasyon girdisi üretir. oracle=True: tahmin yerine gerçek RUL (sadece testler için)."""
    t = generate.build(fleet_cfg)
    col = BOUND_COLUMNS[lower_quantile]
    truth = t["engine_truth"].set_index("engine_id")
    eng = t["engine"].set_index("engine_id")
    engines = {}
    for eid, g in t["prediction"].sort_values(["engine_id", "flight_no"]).groupby("engine_id"):
        total = int(truth.at[eid, "total_flights"])
        true_rul = (total - g.flight_no).to_numpy(dtype=float)
        engines[eid] = EngineTrack(
            eid, eng.at[eid, "base_id"], total, truth.at[eid, "true_fault_mode"],
            true_rul if oracle else g[col].to_numpy(dtype=float),
            true_rul if oracle else g["rul_mid"].to_numpy(dtype=float),
            [truth.at[eid, "true_fault_mode"]] * len(g) if oracle else g["predicted_fault_mode"].tolist())
    bases = {}
    for b in fleet_cfg["bases"]:
        ac = t["aircraft"][t["aircraft"].base_id == b["id"]].aircraft_id.tolist()
        bases[b["id"]] = Base(b["id"], ac, b["sorties_per_week"], b["required_ready_fraction"],
                              min(b["engine_change_bays"], b["technician_teams"]))
    inst = t["engine_installation"].sort_values(["aircraft_id", "position"])
    installed = inst.groupby("aircraft_id").engine_id.apply(list).to_dict()
    depot = t["engine"][t["engine"].location == "depot"]
    # Yedekler: depodaki motorlar; senaryo spare_engines verdiyse ilk N tanesi (kalanlar kullanılmaz)
    cap = {b["id"]: b.get("spare_engines") for b in fleet_cfg["bases"]}
    spares = {b: depot[depot.base_id == b].engine_id.tolist()[:cap[b]] for b in bases}
    kits = {k: dict(v) for k, v in fleet_cfg["modules"].items()}
    fault_kits = t["fault_mode_kit"].groupby("fault_mode").kit_id.apply(list).to_dict()
    return FleetData(bases, engines, installed, eng.flights_flown_day0.to_dict(), spares, kits, fault_kits,
                     dict(fleet_cfg["maintenance"]), dict(fleet_cfg["costs"]))


def as_frame(records: list[dict]) -> pd.DataFrame:
    return pd.DataFrame.from_records(records)
