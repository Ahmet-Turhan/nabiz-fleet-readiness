# Fleet Assumptions (simulated)

> Everything in this document describes a **fictional fleet**. No real aircraft, base, unit or military data is used.
> Values marked **[assumption]** are design choices without an external source; they are set in
> `config/fleet.toml` and can be changed by the scenario engine.

## 1. Aircraft type
A fictional **twin-engine multi-role aircraft** (airlift / tanker / patrol) powered by high-bypass turbofans.
Rationale: N-CMAPSS simulates a large commercial turbofan; military transport, tanker and patrol aircraft
in the real world commonly use commercial airframes and engines, so the framing is consistent with the data.

## 2. Bases and mission profiles
Each N-CMAPSS engine flies a single flight class, so every engine is assigned to the base whose mission profile matches it.

| Base | Mission profile | N-CMAPSS flight class | Aircraft | Engines in pool |
|---|---|---|---|---|
| Training Base (TRN) | training / short sorties, low altitude | 1 (1–3 h) | 10 | 26 |
| Airlift Base (AIR) | airlift | 2 (3–5 h) | 12 | 32 |
| Patrol Base (PAT) | long-range patrol / tanker | 3 (5–7 h) | 12 | 32 |
| **Total** | | | **34** | **90** |

- 68 engines are installed (2 per aircraft); the remaining **22 engines form the depot pipeline** (overhauled engines that replace removed ones).
- Aircraft counts: sized to the engine pool (engine count per flight class). [assumption]
- Engine pool: 90 unique engines from DS01, DS03–DS07, DS08a, DS08c (see `decisions.md` D-013, D-014).

## 3. Time scaling – accelerated degradation
**One N-CMAPSS flight = one mission sortie (no scaling).**
N-CMAPSS engines reach end of life after 48–100 flights. Real engines of this class stay on wing for years.
NABIZ therefore models **accelerated degradation**: engine lives of roughly 6–18 months at the tempo below.
Chosen so that the fleet produces ~1–2 engine removals per week, which gives the planning layer meaningful work.
A scaling factor exists in config (`time_scaling`) but is kept at 1.0. [assumption]

## 4. Operating tempo [assumption]
| Base | Sorties / aircraft / week | Hours / sortie | ≈ Flight hours / aircraft / month |
|---|---|---|---|
| TRN | 3.0 | 2.0 | 26 |
| AIR | 1.5 | 4.0 | 26 |
| PAT | 1.0 | 6.0 | 26 |

Hours per sortie are the midpoints of the N-CMAPSS flight-class ranges. The monthly utilisation is a rough
estimate for military-style operations (well below commercial airline utilisation); no verified source.

## 5. Snapshot ("today")
Installed engines start at a random point of their life, uniformly between 2 % and 98 % (fixed seed). [assumption]
Rationale: in a fleet whose engine changes are spread over time, engines are found at every point of their life
(steady state), so the snapshot should cover nearly the whole life. An earlier 10–90 % range (Phase 0) cut off the
ends and left the low-tempo bases without any near-end-of-life engine on day 0 (D-039).
Resulting day-0 mix (installed engines, conservative bound): TRN 3 Critical / 3 Warning, AIR 2 Warning, PAT 1 Warning, rest Normal.

## 6. Future degradation in the simulation
The simulation **replays each engine's real N-CMAPSS trajectory** flight by flight; no synthetic degradation curve is invented.
When an engine is removed, a depot-pipeline engine is installed and starts its own trajectory from flight 1
(overhauled engines are treated as new – a simplification). If the pipeline is exhausted, trajectories are re-used
with a new seed, and this is logged.

## 7. Maintenance [assumption]
| Event | Duration | Cost (relative units) |
|---|---|---|
| Scheduled engine change (before failure) | 1.5 days | 1.0 |
| Unscheduled engine change (engine reached end of life in service) | 4.0 days | 3.0 |
| Aircraft not mission-ready | per day | 0.2 |
| Depot module overhaul | 45 days + kit waiting time | kit cost |

Capacity per base: 2 engine-change bays, 2 technician teams; one change occupies one bay and one team.

## 8. Parts (module kits) [assumption]
The predicted fault mode (from the Phase 1 classifier) determines which module kits the overhaul needs.

| Module kit | Initial depot stock | Lead time (days) | Kit cost | Demand (kits / year, simulated) |
|---|---|---|---|---|
| Fan | 4 | 30 | 0.5 | 29 |
| LPC | 7 | 45 | 0.4 | 36 |
| HPC | 11 | 60 | 0.8 | 46 |
| HPT | 15 | 75 | 1.0 | 51 |
| LPT | 13 | 60 | 0.6 | 54 |

**Stock sizing (D-043).** Each kit is replenished one-for-one (every kit issued triggers an order). Stock is set with the
standard base-stock rule: the smallest level `S` with `P(Poisson(demand × lead time) ≤ S) ≥ 0.90` (90 % service level).
Demand was estimated from the baseline simulation with unlimited kits (10 seeds). The Phase 0 value (2 per kit) kept the
fleet in a permanent kit shortage (readiness 69 %, 54 days mean kit wait). Lead times and costs remain [assumption].

## 9. Mission demand [assumption]
Each base needs **80 %** of its aircraft mission-ready every day. This is the readiness target used in KPIs and scenarios.

## 10. Cost units
Costs are **relative units**, not currency, to avoid presenting invented monetary figures as real.

## 11. Honest predictions for fleet engines (cross-validation)
Every engine in the fleet must receive RUL and fault-mode predictions from a model that **never saw that engine in training**.
The 90 engines are split into groups (group k-fold); each group is predicted by a model trained on the other groups
(out-of-fold predictions). Because flight-condition profiles are reused across subsets, groups are also built so that the
same flight profile does not appear in both training and prediction where possible (details in Phase 1, `model_report.md`).

## 12. Configurable parameters
All parameters above live in `config/fleet.toml` and are exposed to the scenario engine:
aircraft per base, sorties per week, hours per sortie, required ready fraction, bays, technician teams,
maintenance durations, costs, module stock and lead times, snapshot range, time scaling, seed.

### Adjustable vs fixed
- **Adjustable in scenarios:** aircraft per base, sorties per week, required ready fraction, bays, technician teams,
  maintenance durations, costs, module stock / lead time / cost.
- **Fixed data settings:** seed, base ↔ flight-class mapping, hours per sortie, engines per aircraft, snapshot range,
  time scaling, engine pool. A scenario changes only what the user changes; the seed stays fixed so that
  scenario results are comparable with the baseline.
- **Validation:** a scenario is rejected if a base needs more engines than its flight-class pool holds
  (e.g. Training Base: 26 engines → at most 13 aircraft).
