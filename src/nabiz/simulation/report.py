"""Faz 3 rapor senaryoları ve politikaları (run_scenarios.py ve load_simulation.py ortak kullanır)."""
from __future__ import annotations

from nabiz import config
from nabiz.optimization.cpsat import default_policy
from nabiz.optimization.policy import RuleBasedPolicy

DETAIL_POLICIES = ("rule_based", "optimized")   # günlük tablolar sadece bunlar için yazılır


def report_scenarios(q: float, q_alt: float) -> dict[str, tuple[dict, float]]:
    """Senaryo adı -> (değişiklikler, karar alt sınırı)."""
    return {
        "baseline": ({}, q),
        "lead_time_x2": ({"lead_time_factor": 2.0}, q),
        "tempo_+30%": ({"tempo_factor": 1.3}, q),
        "one_bay_per_base": ({f"bases.{b}.engine_change_bays": 1 for b in ("TRN", "AIR", "PAT")}, q),
        "tempo_+30%_and_lead_time_x2": ({"tempo_factor": 1.3, "lead_time_factor": 2.0}, q),
        "bound_q05_baseline": ({}, q_alt),
        "bound_q05_tempo_+30%": ({"tempo_factor": 1.3}, q_alt),
        # Hangar/ekip darboğazı: değişim süreleri x3 (hangar motor dışı işlerle paylaşılır), tempo +%30
        "capacity_crunch": ({**{f"bases.{b}.engine_change_bays": 1 for b in ("TRN", "AIR", "PAT")},
                             "maintenance.scheduled_engine_change_days": 4.5,
                             "maintenance.unscheduled_engine_change_days": 12.0, "tempo_factor": 1.3}, q),
        "capacity_crunch_2bays": ({"maintenance.scheduled_engine_change_days": 4.5,
                                   "maintenance.unscheduled_engine_change_days": 12.0, "tempo_factor": 1.3}, q),
    }


def policies(cfg: dict, lq: float) -> list:
    oc = config.load("simulation")["optimization"]
    return [RuleBasedPolicy(), RuleBasedPolicy(preorder_kits=True),
            default_policy(cfg, oc, lq, preorder_kits=False), default_policy(cfg, oc, lq, preorder_kits=True)]
