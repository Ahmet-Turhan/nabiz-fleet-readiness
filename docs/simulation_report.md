# Simulation and Decision Report – Phase 3

**All fleet data is simulated.** Readiness is **engine-related only** (D-044).
Reproduce: `python scripts/run_scenarios.py` then `python scripts/make_simulation_figures.py`
(raw results: `artifacts/scenario_results.csv`, `artifacts/service_level_results.csv`).

## 1. Setup
- 34 aircraft, 68 installed + 22 spare engines, 365 days, weekly re-planning over 30 days (`config/simulation.toml`).
- Each engine replays its real N-CMAPSS trajectory; decisions use out-of-fold predictions only (D-019).
  Overhaul consumes kits of the true fault mode (revealed at teardown).
- Stochastic: daily sorties (Poisson), kit lead times (lognormal, σ = 0.25). **Common random numbers:** every policy
  runs on the same 30 report seeds (101–130); differences are paired by seed. Policy development used other seeds
  (201+), the report seeds were not used for design choices (D-047).
- Kit stock: base-stock at 90 % service level (D-043).
- Mean ± 95 % confidence interval of the paired difference: `mean ± 2.045 · sd / √30`.

### Policies
| Name | Removal scheduling | Kit ordering |
|---|---|---|
| `rule_based` (baseline) | engines that will be Critical before the next plan, first free bay (D-041) | reactive (after consumption) |
| `rule_based_preorder` | same | predictive (D-048) |
| `optimized_no_preorder` | CP-SAT, expected cost, spare- and capacity-aware (D-045) | reactive |
| `optimized` (**recommended**) | CP-SAT | predictive |

## 2. Results by scenario (30 seeds)

Cost is in relative units (K9). Differences are `policy − rule_based`, paired by seed.

| Scenario | Readiness rule → optimized | Unscheduled removals rule → optimized | Cost Δ optimized | Cost Δ rule + pre-order | Cost Δ CP-SAT only |
|---|---|---|---|---|---|
| Baseline | 98.3 % → 98.4 % | 5.5 → 5.1 | −0.9 % ± 1.2 | −0.4 % ± 0.4 | −0.7 % ± 1.1 |
| Lead time × 2 | 93.6 % → 95.4 % | 16.6 → 17.6 | **−3.6 % ± 2.0** | **−3.9 % ± 1.9** | +0.5 % ± 2.1 |
| Tempo + 30 % | 95.6 % → 96.3 % | 25.7 → 23.9 | **−3.0 % ± 1.4** | **−4.6 % ± 0.9** | +1.0 % ± 1.4 |
| One bay per base | 98.4 % → 98.3 % | 5.4 → 5.1 | −0.1 % ± 0.9 | −0.4 % ± 0.4 | −0.2 % ± 0.9 |
| Tempo + 30 % and lead time × 2 | 84.6 % → 88.5 % | 33.1 → 31.1 | **−10.0 % ± 1.6** | **−12.5 % ± 1.6** | +0.3 % ± 1.2 |
| Capacity crunch (1 bay, change × 3, tempo + 30 %) | 88.7 % → 89.0 % | 28.6 → 26.7 | +0.9 % ± 1.2 | −1.1 % ± 0.9 | +0.8 % ± 1.2 |
| Capacity crunch, 2 bays | 91.4 % → 92.1 % | 25.7 → 22.9 | −1.3 % ± 1.3 | −1.7 % ± 0.9 | +0.1 % ± 1.3 |

**Capacity-crunch scenarios.** "One bay per base" alone does not bind (bays busy ~16 % of the time), so two scenarios
were added *before* looking at their results: one bay per base, engine-change durations × 3 (4.5 days scheduled,
12 days unscheduled, representing bays shared with non-engine work) and tempo + 30 %; and the same with two bays.
Capacity binds: bay occupancy including queueing rises from 22 % (tempo + 30 %) to 121 % (rule-based, 10 seeds) and
readiness falls to 88.7 %. **CP-SAT scheduling still gives no measurable gain** (readiness +0.1 ± 0.3 points, cost
+0.8 % ± 1.2 without pre-ordering). A plausible explanation: in a saturated hangar most losses come from in-service
failures whose timing no schedule controls, and the rule already serves the most urgent engines first; the optimizer can
only reorder a few slots. Pre-ordering gains are small here because kits are not the bottleneck.

![Policy cost by scenario](figures/policy_cost_by_scenario.png)

**Findings**
1. **Under normal conditions, and even with a saturated hangar, the scheduling policies are equivalent.** A well-designed threshold rule is close to optimal when
   capacity and kits are not binding; differences are inside the noise.
2. **Under logistics stress the gain comes from predictive kit ordering, not from scheduling.** Ordering the kits of
   the *predicted* fault mode when a removal is planned cuts the kit wait roughly in half (lead × 2: 16.2 → 8.8 days)
   and raises readiness by 1.8 points (lead × 2) and 3.9 points (combined stress). This is where the diagnosis model
   (Phase 1) creates operational value. CP-SAT scheduling alone adds nothing measurable (last column).
3. With pre-ordering, the rule-based scheduler is as good as or slightly better than CP-SAT in these scenarios.
   The recommended policy is kept as CP-SAT + pre-ordering because of finding 4, not because it wins every scenario.
4. **The optimizer adapts where hand-set thresholds do not** (section 3): when the decision bound changes, the rule's
   fixed thresholds become too conservative, while CP-SAT re-weighs risk and cost automatically.

## 3. Choice of the conservative bound (D-035)

| | Rule-based q = 0.10 | Rule-based q = 0.05 | Optimized q = 0.10 | Optimized q = 0.05 |
|---|---|---|---|---|
| Unscheduled removals (baseline) | 5.5 | 5.2 | 5.1 | 5.2 |
| Wasted life at scheduled removal (flights) | 8.2 | 9.2 | 8.0 | 8.0 |
| Total cost (baseline) | 296.4 | 300.5 | 293.8 | 294.1 |
| Unscheduled removals (tempo + 30 %) | 25.7 | 25.4 | 23.9 | 23.1 |

The 5 % bound makes the rule remove engines about one flight earlier (+12 % wasted life, +1.4 % cost) without
reducing unscheduled removals meaningfully: the remaining failures come from engines whose degradation the model
does not anticipate (Phase 1, section 3) and from spare or capacity shortages, not from the bound level.
The optimizer is insensitive to the choice because it uses the measured exceedance rate of each bound (D-045).
**Decision: keep q = 0.10.** Near end of life the 10 % bound is already conservative (measured exceedance 5.8 %).

## 4. Kit stock investment and readiness

Stock is recomputed with the base-stock formula for each service level (`kit_service_level` scenario parameter);
"stock investment" is the value of the base-stock levels (Σ stock × kit cost). It is shown next to cost, not added to it,
because no holding-cost rate is assumed.

| Service level | Stock investment | Readiness rule | Readiness optimized | Kit wait rule (days) | Kit wait optimized |
|---|---|---|---|---|---|
| 50 % | 23.6 | 96.5 % | 98.0 % | 10.4 | 2.9 |
| 75 % | 29.7 | 98.1 % | 98.3 % | 2.7 | 0.9 |
| 90 % | 36.4 | 98.3 % | 98.4 % | 0.5 | 0.2 |
| 95 % | 39.7 | 98.4 % | 98.4 % | 0.2 | 0.1 |
| 99 % | 48.1 | 98.4 % | 98.4 % | 0.0 | 0.0 |

![Stock vs readiness](figures/stock_vs_readiness.png)

- With predictive ordering, a 50 % service level (investment 23.6) gives the readiness that reactive ordering needs
  75 % for (29.7): about **20 % less kit investment** for the same engine-related readiness.
- Above 90 % extra stock buys almost nothing.
- Trade-off: pre-ordering brings kits in earlier, so the **average on-hand** inventory value is higher
  (at 90 %: 16.2 vs 12.9 units).

## 5. Sanity checks (tests)
`tests/test_simulation.py`, `tests/test_optimization.py`, `tests/test_scenario.py`:
- Same seed → same result; random numbers independent of the policy.
- Perfect foresight + unlimited capacity + daily planning → no in-service failure.
- Higher tempo → lower readiness. Engines conserved (installed + spare + in overhaul = 90).
- Kit inventory position conserved with and without pre-ordering.
- Plans respect bay capacity, spare engines and one change per aircraft per day; CP-SAT deterministic.
- Invalid scenarios rejected (non-adjustable parameter, engine pool exceeded, unknown base, invalid values).

## 6. Limitations
- Readiness covers engine causes only; no airframe maintenance, crews or mission scheduling.
- Overhauled engines replay their original trajectory as new engines.
- Costs, durations, lead times and capacities are assumptions (`fleet_assumptions.md`); results are relative comparisons,
  not forecasts.
- Kit demand for the service-level formula was estimated from the simulation itself (unlimited kits, 10 seeds).
- The CP-SAT failure model is calibrated on the same out-of-fold predictions that drive the fleet; this may slightly
  favour the optimizer. Its advantage over the rule without pre-ordering is nil in all scenarios, so the conclusion
  does not depend on it.
- Unscheduled removals stay at ~5 per year even with good policies: some engines degrade differently from the
  training engines (Phase 1 finding) and low-tempo bases turn a 7-day Critical threshold into about one flight.
