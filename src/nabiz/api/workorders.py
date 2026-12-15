"""İş emri kuralları (Faz 7, C1, D-071): durum geçişleri ve karar kaydı. Simülasyonu değiştirmez.

Durumlar: open -> assigned -> completed; open/assigned -> cancelled; assigned -> assigned (yeniden atama).
Her değişiklik decision_log'a bir satır ekler; kayıt silinmez ve değiştirilmez.
"""
from __future__ import annotations

from nabiz.errors import NabizError

# (mevcut durum, eylem) -> yeni durum
TRANSITIONS = {
    ("open", "assign"): "assigned",
    ("assigned", "assign"): "assigned",
    ("assigned", "complete"): "completed",
    ("open", "cancel"): "cancelled",
    ("assigned", "cancel"): "cancelled",
}
LOG_ACTION = {"assign": "assigned", "complete": "completed", "cancel": "cancelled", "note": "note"}
ACTIVE = ("open", "assigned")


def next_status(status: str, action: str) -> str:
    """Geçerli bir geçişse yeni durumu döndürür; not eklemek durumu değiştirmez."""
    if action == "note":
        return status
    new = TRANSITIONS.get((status, action))
    if new is None:
        raise NabizError("work_order.transition", status=409, current=status, action=action)
    return new


def validate_assignment(bay: int | None, day: int | None, sim_day: int, capacity: int, horizon: int) -> None:
    """Atama: hangar 1..kapasite, gün bugünden önce olamaz ve simülasyon ufkunu aşamaz."""
    if bay is None or day is None:
        raise NabizError("work_order.assignment_missing")
    if not 1 <= bay <= capacity:
        raise NabizError("work_order.bay_range", max=capacity)
    if not sim_day <= day <= horizon:
        raise NabizError("work_order.day_range", min=sim_day, max=horizon)


def overtaken(status: str, aircraft_id: str | None, sim: dict) -> bool:
    """Simülasyon iş emrinin önüne geçti mi? Açık/atanmış iş emrinin motoru artık o uçakta değilse evet."""
    if status not in ACTIVE:
        return False
    return sim["status"] in ("spare", "in_overhaul") or sim.get("aircraft_id") != aircraft_id
