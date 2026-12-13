# Database Schema – Phase 2

SQL Server database `NABIZ` (default: localhost, Windows authentication; settings in `.env`, template `.env.example`).
DDL: `src/nabiz/db/schema.sql` (re-runnable). Build: `python scripts/build_fleet.py` (generates the fleet, writes
`data/processed/fleet/*.csv`, creates the database if missing, applies the schema, loads all tables in one transaction).
**All fleet data is simulated** (fictional bases and aircraft, see `fleet_assumptions.md`).
Simulation output tables (scenarios, daily KPIs, maintenance events, plans) are added in Phase 3.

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
