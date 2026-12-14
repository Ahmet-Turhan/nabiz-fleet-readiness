"""Öncelikli uyarılar (Faz 6, B2): mevcut ekran verisinden türetilir, yeni veri kaynağı yok.

Her uyarı bir aksiyona bağlanır (link). Aynı tür tek satırda birleştirilir, önem sırasına dizilir ve
en fazla `max_shown` tanesi döner. Metin API'de değil: arayüz `alert.<code>` anahtarıyla kendi dilinde kurar.
"""
from __future__ import annotations

# Küçük sayı = daha önemli. Uçak bugün yerde > karar bekleyen kritik motor > kapasite/tedarik > erken işaret
SEVERITY = {"engine.failed": 0, "base.below_demand": 1, "engine.critical_unplanned": 1, "supply.nmcs": 2,
            "parts.risk": 2, "bay.overload": 2, "engine.risk_up": 3}
RISK_RANK = {"Normal": 0, "Warning": 1, "Critical": 2}


def _group(code: str, items: list[dict], link_one: str, link_many: str) -> dict | None:
    """Aynı türdeki motorları tek uyarıda topla; tek motorsa doğrudan motora git."""
    if not items:
        return None
    serials = [i["serial"] for i in items]
    return {"code": code, "severity": SEVERITY[code], "count": len(items), "subjects": serials,
            "link": link_one.format(serial=serials[0]) if len(items) == 1 else link_many}


def build_alerts(summary: dict, rows: list[dict], prev_rows: list[dict] | None, bay_load: dict[str, float],
                 bay_threshold: float, max_shown: int) -> dict:
    """summary: /fleet/summary, rows: motor satırları (gün N), prev_rows: gün N-1 (yoksa None),
    bay_load: üs -> 7 günlük doluluk."""
    inst = [r for r in rows if r["risk"]]
    alerts = [
        _group("engine.failed", [r for r in rows if r["status"] == "failed"], "/engines/{serial}", "/"),
        _group("engine.critical_unplanned",
               [r for r in inst if r["risk"] == "Critical" and r["status"] == "installed" and r["planned_removal_day"] is None],
               "/engines/{serial}", "/plan"),
        _group("parts.risk", [r for r in inst if r["parts_risk_kits"]], "/engines/{serial}", "/parts"),
    ]
    below = [b for b in summary["bases"] if b["below_demand"]]
    if below:
        alerts.append({"code": "base.below_demand", "severity": SEVERITY["base.below_demand"], "count": len(below),
                       "subjects": [b["base_id"] for b in below], "link": "/"})
    if summary["fleet"].get("nmcs", 0) > 0:
        alerts.append({"code": "supply.nmcs", "severity": SEVERITY["supply.nmcs"], "count": summary["fleet"]["nmcs"],
                       "subjects": [b["base_id"] for b in summary["bases"] if b.get("nmcs", 0) > 0], "link": "/parts"})
    over = [b for b, v in sorted(bay_load.items()) if v >= bay_threshold]
    if over:
        alerts.append({"code": "bay.overload", "severity": SEVERITY["bay.overload"], "count": len(over),
                       "subjects": over, "link": "/plan"})
    if prev_rows is not None:
        before = {r["engine_id"]: r["risk"] for r in prev_rows}
        worse = [r for r in inst if before.get(r["engine_id"]) and RISK_RANK[r["risk"]] > RISK_RANK[before[r["engine_id"]]]]
        alerts.append(_group("engine.risk_up", worse, "/engines/{serial}", "/"))
    alerts = sorted((a for a in alerts if a), key=lambda a: (a["severity"], -a["count"]))
    return {"total": len(alerts), "alerts": alerts[:max_shown]}
