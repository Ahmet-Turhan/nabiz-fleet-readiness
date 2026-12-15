"""Olay tabanlı filo simülasyonu (SimPy, günlük adım).

Bir gün: (1) planlama günüyse politika plan yapar, (2) bugüne planlanan sökümler başlar,
(3) hazır uçaklar uçar; ömrünün sonuna gelen motor sahada arızalanır, (4) günün KPI kaydı alınır.
Gerçek değerler sadece olayları yürütür; politika yalnız tahminleri görür.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import simpy

from nabiz.optimization.policy import EngineView, PlanningSnapshot, Policy, change_days, risk_class
from nabiz.simulation.data import FleetData
from nabiz.simulation.shocks import Shock


@dataclass
class SimSettings:
    horizon_days: int
    plan_interval_days: int
    plan_horizon_days: int
    lead_time_sigma: float
    critical_days: float
    warning_days: float


@dataclass
class SimResult:
    daily: pd.DataFrame           # gün x üs: K1-K3, risk sayıları, yedek
    events: pd.DataFrame          # sökümler ve overhaul'lar
    kits: pd.DataFrame            # gün x kit stoğu (K10)
    plans: pd.DataFrame           # haftalık plan anlık görüntüleri
    summary: dict = field(default_factory=dict)


class FleetSimulation:
    def __init__(self, data: FleetData, policy: Policy, settings: SimSettings, seed: int,
                 shocks: tuple[Shock, ...] = ()):
        self.d, self.policy, self.s, self.seed = data, policy, settings, seed
        self.shocks = tuple(shocks)
        self.env = simpy.Environment()
        self.base_of = {ac: b.base_id for b in data.bases.values() for ac in b.aircraft}
        self.aircraft = sorted(self.base_of)
        self.installed = {ac: list(v) for ac, v in data.installed.items()}
        self.flown = {e: data.flown_day0.get(e, 0) for e in data.engines}
        self.in_maint = {ac: 0 for ac in self.aircraft}
        # NMCS: yedek motor bekleyen değişim sayısı (uçak başına); kalan bakım günleri NMCM sayılır
        self.awaiting_spare = {ac: 0 for ac in self.aircraft}
        self.failed: set[str] = set()
        self.active_until: dict[str, list[float]] = {b: [] for b in data.bases}
        self.plan: dict[str, int] = {}
        self.overhaul_eta: dict[str, tuple[str, float]] = {}   # depo: motor -> (üs, beklenen dönüş günü)
        self.spares = {b: simpy.Store(self.env) for b in data.bases}
        for b, lst in data.spares.items():
            self.spares[b].items.extend(lst)
        cap = {b: data.bases[b].capacity for b in data.bases}
        # Öncelikli kaynak: eşit öncelikte sıra eskisi gibi (FIFO); hangar kaybı şoku önce alır (C3)
        self.bays = {b: simpy.PriorityResource(self.env, capacity=max(cap[b], 1)) for b in data.bases}
        self.kits = {k: simpy.Container(self.env, init=v["initial_stock"]) for k, v in data.kits.items()}
        self.kit_orders = {k: 0 for k in data.kits}
        # Ön sipariş: stok pozisyonunu geçici +1 yapar; bir sonraki tüketimde yeniden sipariş verilmez (D-048)
        self.preorder_credit = {k: 0 for k in data.kits}
        self.preordered: set[str] = set()
        self.kit_in_transit = {k: 0 for k in data.kits}
        # Ortak rastgele sayılar: rastgelelik politikadan bağımsız, önceden üretilir
        rng = np.random.default_rng([seed, 1])
        lam = np.array([data.bases[self.base_of[ac]].sorties_per_week / 7 for ac in self.aircraft])
        self.sorties = rng.poisson(lam, size=(settings.horizon_days + 1, len(self.aircraft)))
        sig = settings.lead_time_sigma
        lt_rng = np.random.default_rng([seed, 2])
        self.lead_factor = {k: lt_rng.lognormal(-sig ** 2 / 2, sig, size=2000) for k in sorted(data.kits)}
        # Operasyon dalgası: ek uçuşlar ayrı akıştan; şok yoksa hiç üretilmez, diğer akışlar değişmez
        self.extra_sorties = np.zeros_like(self.sorties)
        surges = [x for x in self.shocks if x.kind == "surge"]
        if surges:
            srng = np.random.default_rng([seed, 3])
            for x in surges:
                hit = np.array([x.hits(self.base_of[ac]) for ac in self.aircraft])
                for day in range(x.start, min(x.end, settings.horizon_days + 1)):
                    self.extra_sorties[day] += srng.poisson(lam * (x.severity - 1)) * hit
        self.events: list[dict] = []
        self.daily: list[dict] = []
        self.kit_log: list[dict] = []
        self.plan_log: list[dict] = []

    # --- yardımcılar ---
    def _rate(self, base: str) -> float:
        rate = self.d.bases[base].sorties_per_week / 7
        for x in self.shocks:                       # dalga sürerken planlayıcı artan tempoyu bilir
            if x.kind == "surge" and x.active(self.env.now) and x.hits(base):
                rate *= x.severity
        return rate

    def _views(self) -> list[EngineView]:
        out = []
        for ac in self.aircraft:
            if self.in_maint[ac]:
                continue
            b = self.base_of[ac]
            for e in self.installed[ac]:
                lo, mid, fault = self.d.engines[e].prediction_at(self.flown[e])
                out.append(EngineView(e, ac, b, self.flown[e], lo, mid, fault, lo / self._rate(b)))
        return out

    def _busy(self, day: int, horizon: int) -> dict[str, list[int]]:
        return {b: [sum(1 for u in ends if u > day + k) for k in range(horizon)]
                for b, ends in self.active_until.items()}

    def _snapshot(self, day: int) -> PlanningSnapshot:
        h = self.s.plan_horizon_days
        return PlanningSnapshot(
            day, h, self._views(), {b: x.capacity for b, x in self.d.bases.items()}, self._busy(day, h),
            {b: len(st.items) for b, st in self.spares.items()},
            {k: int(c.level) for k, c in self.kits.items()},
            {k: v["lead_time_days"] for k, v in self.d.kits.items()}, self.d.fault_kits,
            change_days(self.d.maintenance["scheduled_engine_change_days"]),
            self.s.critical_days, self.s.warning_days,
            {b: sorted(max(0.0, eta - day) for bb, eta in self.overhaul_eta.values() if bb == b)
             for b in self.d.bases})

    def snapshot(self, day: int) -> PlanningSnapshot:
        """Politikanın göreceği durum (API karşılaştırma ekranı için de kullanılır)."""
        return self._snapshot(day)

    def engine_views(self) -> list[EngineView]:
        return self._views()

    def _ready(self, ac: str) -> bool:
        return self.in_maint[ac] == 0 and not any(e in self.failed for e in self.installed[ac])

    # --- süreçler ---
    def _engine_change(self, ac: str, engine: str, kind: str):
        b = self.base_of[ac]
        t_request = self.env.now
        spare = yield self.spares[b].get()            # planlı sökümde yedek zaten hazır; arızada beklenebilir
        self.awaiting_spare[ac] -= 1
        with self.bays[b].request() as req:
            yield req
            dur = self.d.maintenance[f"{kind}_engine_change_days"]
            self.active_until[b].append(self.env.now + dur)
            yield self.env.timeout(dur)
            self.active_until[b].remove(self.env.now)
        slot = self.installed[ac].index(engine)
        self.installed[ac][slot] = spare
        self.failed.discard(engine)
        self.in_maint[ac] -= 1
        track = self.d.engines[engine]
        self.events.append({"day": t_request, "end_day": self.env.now, "event": f"{kind}_removal", "base_id": b,
                            "aircraft_id": ac, "engine_id": engine, "replacement_engine_id": spare,
                            "flights_flown": self.flown[engine],
                            "true_remaining_flights": track.total_flights - self.flown[engine],
                            "cost": self.d.costs[f"{kind}_removal"]})
        self.env.process(self._overhaul(engine, b))

    def _overhaul(self, engine: str, base: str):
        start, kit_cost = self.env.now, 0.0
        overhaul = self.d.maintenance["depot_overhaul_days"]
        for k in self.d.fault_kits[self.d.engines[engine].true_fault_mode]:   # söküm sonrası gerçek ihtiyaç
            t0 = self.env.now
            # Beklenen dönüş: kit stokta yoksa nominal teslim süresi kadar gecikme varsayılır
            wait = 0 if self.kits[k].level > 0 else self.d.kits[k]["lead_time_days"]
            self.overhaul_eta[engine] = (base, t0 + wait + overhaul)
            yield self.kits[k].get(1)
            kit_cost += self.d.kits[k]["kit_cost"]
            self.events.append({"day": t0, "end_day": self.env.now, "event": "kit_issue", "base_id": base,
                                "engine_id": engine, "kit_id": k, "kit_wait_days": self.env.now - t0,
                                "cost": self.d.kits[k]["kit_cost"]})
            if self.preorder_credit[k] > 0:
                self.preorder_credit[k] -= 1
            else:
                self.env.process(self._reorder(k))
        self.overhaul_eta[engine] = (base, self.env.now + overhaul)
        yield self.env.timeout(overhaul)
        self.overhaul_eta.pop(engine, None)
        self.preordered.discard(engine)
        self.flown[engine] = 0                                               # overhaul sonrası yeni kabul edilir
        self.events.append({"day": start, "end_day": self.env.now, "event": "overhaul_done", "base_id": base,
                            "engine_id": engine, "cost": 0.0})
        self.spares[base].put(engine)

    def _preorder(self, day: int):
        """Bu planlama aralığında sökülecek motorlar için tahmin edilen arıza modunun kitlerini önceden sipariş et."""
        for e, d in self.plan.items():
            if e in self.preordered or d >= day + self.s.plan_interval_days:
                continue
            self.preordered.add(e)
            fault = self.d.engines[e].prediction_at(self.flown[e])[2]
            for k in self.d.fault_kits[fault]:
                self.preorder_credit[k] += 1
                self.events.append({"day": day, "end_day": day, "event": "kit_preorder", "engine_id": e,
                                    "kit_id": k, "cost": 0.0})
                self.env.process(self._reorder(k))

    def _reorder(self, kit: str):
        n = self.kit_orders[kit]
        self.kit_orders[kit] += 1
        self.kit_in_transit[kit] += 1
        factor = self.lead_factor[kit][n % len(self.lead_factor[kit])]
        for x in self.shocks:                       # tedarikçi sorunu: pencerede verilen siparişler gecikir
            if x.kind == "supplier" and x.active(self.env.now):
                factor *= x.severity
        yield self.env.timeout(self.d.kits[kit]["lead_time_days"] * factor)
        self.kit_in_transit[kit] -= 1
        yield self.kits[kit].put(1)

    def _bay_loss(self, x: Shock):
        """Hangar kaybı: pencere başından itibaren severity kadar hangarı (boşaldıkça, önce) alır, sonunda bırakır."""
        b = x.base
        yield self.env.timeout(x.start)
        held = []
        for _ in range(min(int(x.severity), self.bays[b].capacity)):
            req = self.bays[b].request(priority=-1)
            yield req | self.env.timeout(max(0.0, x.end - self.env.now))
            if not req.triggered:                                   # pencere bitti, hangar boşalmadı
                req.cancel()
                break
            held.append(req)
            self.active_until[b].append(float(x.end))                # planlayıcı hangarı dolu görür
        if self.env.now < x.end:
            yield self.env.timeout(x.end - self.env.now)
        for req in held:
            self.active_until[b].remove(float(x.end))
            self.bays[b].release(req)

    def _days(self):
        for day in range(self.s.horizon_days + 1):
            if day % self.s.plan_interval_days == 0:
                self.plan = self.policy.plan(self._snapshot(day))
                if getattr(self.policy, "preorder_kits", False):
                    self._preorder(day)
                self.plan_log += [{"plan_day": day, "engine_id": e, "planned_day": d} for e, d in self.plan.items()]
            self._start_planned(day)
            self._fly(day)
            self._record(day)
            yield self.env.timeout(1)

    def _start_change(self, ac: str, engine: str, kind: str) -> None:
        # Uçak aynı anda bakıma alınır (süreç bir sonraki adımda başlasa da bugün uçmamalı)
        self.in_maint[ac] += 1
        self.awaiting_spare[ac] += 1                  # yedek alınana kadar (aynı gün kaydı için burada)
        self.env.process(self._engine_change(ac, engine, kind))

    def _start_planned(self, day: int):
        free = {b: len(st.items) for b, st in self.spares.items()}
        due = []
        for ac in self.aircraft:
            if self.in_maint[ac]:
                continue
            for e in self.installed[ac]:
                pd_ = self.plan.get(e)
                if pd_ is not None and pd_ <= day and e not in self.failed:
                    lo = self.d.engines[e].prediction_at(self.flown[e])[0]
                    due.append((pd_, lo, ac, e))
        # Yedek motor kıtsa öncelik: plan günü en eski, sonra kalan ömrü en az olan
        started: set[str] = set()
        for _, _, ac, e in sorted(due):
            b = self.base_of[ac]
            if ac in started or free[b] == 0:                               # aynı gün uçak başına bir değişim
                continue
            free[b] -= 1
            started.add(ac)
            del self.plan[e]
            self._start_change(ac, e, "scheduled")

    def _fly(self, day: int):
        for i, ac in enumerate(self.aircraft):
            for _ in range(int(self.sorties[day, i] + self.extra_sorties[day, i])):
                if not self._ready(ac):
                    break
                for e in self.installed[ac]:
                    self.flown[e] += 1
                    if self.flown[e] >= self.d.engines[e].total_flights:
                        self.failed.add(e)
                for e in [x for x in self.installed[ac] if x in self.failed]:
                    self.plan.pop(e, None)
                    self._start_change(ac, e, "unscheduled")

    def _record(self, day: int):
        views = {v.engine_id: v for v in self._views()}
        for b, base in self.d.bases.items():
            ready = sum(self._ready(ac) for ac in base.aircraft)
            # Hazır olmayan uçak: yedek motor bekliyorsa NMCS (tedarik), değilse NMCM (bakım: bay veya değişim).
            # Bugün başlayan değişim yedeği bir sonraki adımda alır; depoda yedek varsa beklemiyor sayılır.
            waiting = sum(self.awaiting_spare[ac] for ac in base.aircraft)
            unmet = max(0, waiting - len(self.spares[b].items))
            nmcs = min(unmet, sum(not self._ready(ac) and self.awaiting_spare[ac] > 0 for ac in base.aircraft))
            risk = [risk_class(v.days_left, self.s.critical_days, self.s.warning_days)
                    for v in views.values() if v.base_id == b]
            crit = [e for e, v in views.items() if v.base_id == b and
                    risk_class(v.days_left, self.s.critical_days, self.s.warning_days) == "Critical"]
            self.daily.append({
                "day": day, "base_id": b, "assigned": len(base.aircraft), "ready": ready,
                "readiness": ready / len(base.aircraft),
                "below_demand": ready / len(base.aircraft) < base.required_ready_fraction,
                "in_maintenance": sum(self.in_maint[ac] > 0 for ac in base.aircraft),
                "nmcm": len(base.aircraft) - ready - nmcs, "nmcs": nmcs,
                "critical": risk.count("Critical"), "warning": risk.count("Warning"),
                "critical_backlog": sum(e not in self.plan for e in crit),
                "spares": len(self.spares[b].items)})
        for k, c in self.kits.items():
            self.kit_log.append({"day": day, "kit_id": k, "stock": int(c.level)})

    def run(self, until_day: int | None = None) -> SimResult:
        """Simülasyonu çalıştırır. until_day verilirse o günün sonunda durur; durum (installed, flown, plan,
        spares, kits) o güne aittir. Rastgele sayılar önceden üretildiği için N. güne kadarki sonuç tam koşuyla aynıdır."""
        last = self.s.horizon_days if until_day is None else min(until_day, self.s.horizon_days)
        self.env.process(self._days())
        for x in self.shocks:
            if x.kind == "bay_loss":
                self.env.process(self._bay_loss(x))
        self.env.run(until=last + 1)
        r = SimResult(pd.DataFrame(self.daily), pd.DataFrame(self.events), pd.DataFrame(self.kit_log),
                      pd.DataFrame(self.plan_log, columns=["plan_day", "engine_id", "planned_day"]))
        r.summary = summarize(r, self.d)
        return r


def summarize(r: SimResult, data: FleetData) -> dict:
    """Bir tekrarın KPI özeti (kpi_definitions.md K2, K3, K7–K10)."""
    ev, daily = r.events, r.daily
    rem = ev[ev.event.str.endswith("_removal")] if len(ev) else ev
    n_rem = len(rem)
    unsched = int((rem.event == "unscheduled_removal").sum()) if n_rem else 0
    sched = rem[rem.event == "scheduled_removal"] if n_rem else rem
    kits = ev[ev.event == "kit_issue"] if len(ev) else ev
    down_days = float((daily.assigned - daily.ready).sum())
    fleet = daily.groupby("day")[["ready", "assigned"]].sum()
    removal_cost = float(rem.cost.sum()) if n_rem else 0.0
    kit_cost = float(kits.cost.sum()) if len(kits) else 0.0
    return {
        "readiness_mean": float((fleet.ready / fleet.assigned).mean()),                          # K2
        **{f"readiness_{b}": float(g.readiness.mean()) for b, g in daily.groupby("base_id")},
        "shortfall_days": int(daily.below_demand.sum()),                                       # K3 (üs-gün)
        "removals": n_rem, "unscheduled_removals": unsched,
        "unscheduled_rate": unsched / n_rem if n_rem else 0.0,                                  # K7
        "wasted_life_mean": float(sched.true_remaining_flights.mean()) if len(sched) else 0.0,  # K8
        "aircraft_down_days": down_days,
        "nmcm_days": float(daily.nmcm.sum()), "nmcs_days": float(daily.nmcs.sum()),   # K11, K12
        "total_cost": removal_cost + kit_cost + down_days * data.costs["aircraft_down_per_day"],  # K9
        "kit_zero_stock_days": int((r.kits.stock == 0).sum()),                                  # K10
        "kit_wait_mean": float(kits.kit_wait_days.mean()) if len(kits) else 0.0,
        # Stok yatırımı: depodaki kitlerin ortalama değeri (göreli birim); maliyete eklenmez, ayrı gösterilir
        "stock_investment_mean": float(r.kits.assign(v=r.kits.kit_id.map(
            {k: v["kit_cost"] for k, v in data.kits.items()}) * r.kits.stock).groupby("day").v.sum().mean()),
    }
