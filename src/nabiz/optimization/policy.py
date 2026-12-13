"""Bakım politikaları için ortak arayüz ve kural tabanlı (baseline) politika.

Politika sadece tahminleri görür (PlanningSnapshot); gerçek ömür veya gerçek arıza modu ona verilmez.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class EngineView:
    engine_id: str
    aircraft_id: str
    base_id: str
    flown: int
    rul_low: float
    rul_mid: float
    predicted_fault: str
    days_left: float              # temkinli alt sınırdan: rul_low / günlük tempo


@dataclass(frozen=True)
class PlanningSnapshot:
    day: int
    horizon_days: int
    engines: list[EngineView]                 # takılı ve bakımda olmayan motorlar
    capacity: dict[str, int]                  # üs -> aynı anda motor değişimi
    busy: dict[str, list[int]]                # üs -> ufuk boyunca her gün dolu kapasite
    spares: dict[str, int]                    # üs -> hazır yedek motor
    kit_stock: dict[str, int]
    kit_lead_time: dict[str, int]
    fault_kits: dict[str, list[str]]
    change_days: int                          # planlı değişimin kapladığı gün sayısı
    critical_days: float
    warning_days: float
    spare_returns: dict[str, list[float]] = field(default_factory=dict)   # üs -> overhaul'dan dönüşe kalan gün


Plan = dict[str, int]                         # engine_id -> planlanan mutlak gün


class Policy(Protocol):
    name: str

    def plan(self, s: PlanningSnapshot) -> Plan: ...


def risk_class(days_left: float, critical_days: float, warning_days: float) -> str:
    """K4 risk sınıfı."""
    if days_left <= critical_days:
        return "Critical"
    return "Warning" if days_left <= warning_days else "Normal"


class RuleBasedPolicy:
    """Her planlamada: bir sonraki planlamaya kadar Critical olacak motorlar (days_left <= critical_days + lookahead),
    kalan güne göre sırayla, üssün ilk boş değişim gününe konur. lookahead = planlama aralığı (D-041)."""
    def __init__(self, lookahead_days: float = 7, preorder_kits: bool = False):
        self.lookahead_days = lookahead_days
        self.preorder_kits = preorder_kits
        self.name = "rule_based" + ("_preorder" if preorder_kits else "")

    def plan(self, s: PlanningSnapshot) -> Plan:
        busy = {b: list(v) for b, v in s.busy.items()}
        plan: Plan = {}
        for e in sorted(s.engines, key=lambda e: e.days_left):
            if e.days_left > s.critical_days + self.lookahead_days:
                break
            slots = busy[e.base_id]
            for d in range(s.horizon_days - s.change_days + 1):
                if all(slots[d + k] < s.capacity[e.base_id] for k in range(s.change_days)):
                    for k in range(s.change_days):
                        slots[d + k] += 1
                    plan[e.engine_id] = s.day + d
                    break
        return plan


def change_days(duration: float) -> int:
    return max(1, math.ceil(duration))
