# KPI Definitions

Single source of truth for metrics. Model, simulation, API, UI and Power BI use these definitions.
Thresholds live in `config/kpi.toml` and are scenario-adjustable.

## Conventions
- **Time unit:** day. "This week" = the next 7 days from the current simulation day.
- **Conservative estimate:** decisions use the lower bound of the RUL interval, `RUL_low` (quantile chosen in Phase 1, e.g. 10th percentile).
- **Flights → days:** `days_left = RUL_low / (sorties_per_week / 7)` using the engine's base tempo.
- **Availability column:** *Live* = computable in real operations from observed data; *Sim only* = needs ground truth that only the simulation knows.

## Fleet and readiness

| # | KPI | Definition | Availability |
|---|---|---|---|
| K1 | Aircraft mission capable (MC) | Both engines installed and serviceable, aircraft not in engine maintenance. **Engine-related only:** airframe maintenance and other failures are not modelled (D-044). | Live |
| K2 | Mission Capable rate (engine-related) | `mission capable aircraft / assigned aircraft` per day, per base and fleet. Period value = mean of daily values. Shown as "MC rate"; database and API fields keep the name `readiness`. | Live |
| K3 | Demand shortfall days | Days on which K2 < `required_ready_fraction` (default 0.80), per base. | Live |

## Engine risk

| # | KPI | Definition | Availability |
|---|---|---|---|
| K4 | Risk class | **Critical:** `days_left ≤ 7` · **Warning:** `7 < days_left ≤ 30` · **Normal:** `days_left > 30` | Live |
| K4b | Parts-risk flag | Set when a module kit required by the predicted fault mode cannot arrive before the engine's planned removal: `stock(kit) = 0` and `lead_time(kit) > days_left`. Shown alongside K4. | Live |

## Maintenance

| # | KPI | Definition | Availability |
|---|---|---|---|
| K5 | Maintenance load | `planned engine-change days / available bay-team days` over the next 7 and 30 days, per base. Available capacity = `min(bays, teams) × days`. | Live |
| K6 | Critical backlog | Number of Critical engines without a scheduled removal. | Live |
| K7 | Unscheduled removal rate | `unscheduled removals / all removals` over the period. | Live (after the fact) |
| K8 | Wasted life | Mean true remaining life (flights) of engines at scheduled removal. | **Sim only** |
| K9 | Total cost | `Σ removal costs + Σ kit costs + aircraft-down days × aircraft_down_per_day` (relative units). | Live |
| K10 | Parts waiting | Days with zero stock per kit; mean kit waiting time per overhaul. | Live |
| K11 | NMCM (not mission capable, maintenance) | Aircraft not mission capable whose spare engine is available: waiting for a bay or in an engine change. Daily count per base; aircraft-days over a period. | Live |
| K12 | NMCS (not mission capable, supply) | Aircraft not mission capable while waiting for a spare engine (the spare pool is empty, usually because overhauls wait for kits). Daily count per base; aircraft-days over a period. | Live |

Every day and base: `mission capable + NMCM + NMCS = assigned aircraft` (enforced by a database check). Engine-related only, like K2.

K7, K8 and K9 are the main measures for comparing the optimized plan with the rule-based plan:
removing too early raises K8, removing too late raises K7.

## Model metrics (reported in `model_report.md`)
- **RUL:** RMSE, MAE, NASA scoring function, interval coverage (share of true RUL inside the interval) and mean interval width.
- **Fault mode:** macro-F1 and confusion matrix.
