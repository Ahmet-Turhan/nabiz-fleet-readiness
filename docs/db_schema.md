# Database Schema – Phase 2

SQL Server database `NABIZ` (default: localhost, Windows authentication; settings in `.env`, template `.env.example`).
DDL: `src/nabiz/db/schema.sql` (re-runnable). Build: `python scripts/build_fleet.py` (generates the fleet, writes
`data/processed/fleet/*.csv`, creates the database if missing, applies the schema, loads all tables in one transaction).
**All fleet data is simulated** (fictional bases and aircraft, see `fleet_assumptions.md`).
Simulation output tables: see section "Simulation tables (Phase 3)" below.

## Tables

| Table | Rows | Key | Content |
|---|---|---|---|
| `base` | 3 | base_id | Bases and their parameters from `config/fleet.toml` |
| `aircraft` | 34 | aircraft_id | Fictional tail numbers (`TRN-01` …), FK base |
| `engine` | 90 | engine_id | Source subset/unit, flight class, home base, day-0 location (`installed`/`depot`), flights flown at day 0 |
| `engine_installation` | 68 | engine_id | Day-0 aircraft and position (1/2); unique (aircraft, position) |
| `engine_truth` | 90 | engine_id | **Ground truth, simulation only:** true fault mode, total life, degradation onset. Used for evaluation and K8; never exposed as diagnosis |
| `engine_flight` | 6,825 | engine_id, flight_no | Per-flight sensor residual summaries for trend charts |
| `prediction` | 6,825 | engine_id, flight_no | Out-of-fold RUL interval (low/mid/high), 7 fault-mode probabilities, predicted mode; FK engine_flight |
| `prediction_explanation` | 34,125 | engine_id, flight_no, rank | Top-5 SHAP features per prediction; FK prediction |
| `module_kit` | 5 | kit_id | Initial stock, lead time, cost |
| `fault_mode_kit` | 13 | fault_mode, kit_id | Kits required per fault mode (e.g. HPT+LPT → HPT, LPT) |

View `v_engine_status_day0`: installed engines with aircraft, position and the prediction after their last flown flight.

## Relationships

```
base 1─* aircraft 1─* engine_installation *─1 engine 1─1 engine_truth
base 1─* engine 1─* engine_flight 1─1 prediction 1─* prediction_explanation
module_kit 1─* fault_mode_kit
```

## Integrity rules
- Check constraints: location values, position 1/2, `0 ≤ rul_low ≤ rul_mid ≤ rul_high`, SHAP rank 1–5, non-negative stock and lead time.
- Indexes: primary keys (clustered), `aircraft(base_id)`, `engine(base_id, location)`.
- Tests (`tests/test_fleet.py`): counts match config, two engines per aircraft of the base's flight class, no engine
  in two places, day-0 position inside the engine's life, a prediction for every flight, ground truth absent from
  operational tables, same seed → same fleet, database row counts = generated tables.

## Simulation tables (Phase 3)

DDL: `src/nabiz/db/schema_simulation.sql`. Load: `python scripts/run_scenarios.py` then `python scripts/load_simulation.py`
(re-runs the detailed runs with the same seeds and checks that their summaries equal the report, D-051).
Re-running `build_fleet.py` drops these tables (they reference fleet tables); load them again afterwards.

| Table | Rows (report) | Key | Content |
|---|---|---|---|
| `scenario` | 9 | scenario_id | Report scenarios: overrides (JSON) and decision bound |
| `scenario_run` | 1,080 | run_id; unique (scenario, policy, seed) | One replication of a scenario with one policy; summary KPIs (K2, K3, K7–K10, stock investment); `has_detail` marks runs with daily data |
| `kpi_daily` | 592,920 | run_id, day, base_id | Daily readiness, maintenance, risk counts, critical backlog, spares (rule_based and optimized only) |
| `maintenance_event` | 282,688 | event_id | Removals, kit issues, kit pre-orders, completed overhauls; `true_remaining_flights` is simulation-only (K8) |
| `planned_removal` | 112,760 | run_id, plan_day, engine_id | Weekly plan snapshots |
| `kit_inventory_daily` | 988,200 | run_id, day, kit_id | Depot stock per kit and day (K10) |

Detail is stored for `rule_based` and `optimized` only (540 runs); ablation variants keep summaries (D-051).
Readiness is engine-related only (D-044). `aircraft_id` in events has no FK because scenarios may change aircraft counts.

## Work orders and decision log (Phase 7, D-071)

Created by `src/nabiz/db/schema_workorders.sql` (create-if-missing). A simulation reload keeps them; a fleet rebuild (`schema.sql`) drops them, because engines change. Docker init applies the file on every start, so a 1.1 database gets the tables on upgrade.

| Table | Rows | Key | Content |
|---|---|---|---|
| `work_order` | user | work_order_id (identity) | Engine (FK), base (FK), aircraft at creation, source (`alert` with alert code, `plan` or `manual`), sim day opened, planned removal day and kits at creation, assigned bay and day, status (`open`, `assigned`, `completed`, `cancelled`), note, UTC timestamps. Filtered unique index: one open or assigned work order per engine. Checks: alert source needs a code; assigned/completed need bay and day |
| `decision_log` | user | log_id (identity) | One row per change: work order (FK), action, from and to status, demo role (`planner`/`manager`), sim day, detail, UTC time. Append-only in the API |

Allowed transitions (API, tested): open → assigned, assigned → assigned (reassign), assigned → completed, open/assigned → cancelled (reason required). Work orders never change the simulation; when the simulation has moved past one (the engine left the aircraft), the API flags it as `overtaken`, computed on read, not stored.
