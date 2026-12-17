# Architecture

Status: Phase 0 draft. Related: `fleet_assumptions.md`, `kpi_definitions.md`, `decisions.md`.

## 1. Overview

```
N-CMAPSS .h5 (28 GB raw, per-second)
   │  src/nabiz/ml/features  – per-flight features, operating-condition normalization
   ▼
Per-flight table (~7k rows, CSV)
   │  src/nabiz/ml           – RUL quantile model + fault-mode classifier, group k-fold, SHAP
   ▼
Out-of-fold predictions for every (engine, flight)  ──►  artifacts/ (models, CSV)
   │  src/nabiz/fleet        – fleet generation from config/fleet.toml
   │  src/nabiz/db           – load into SQL Server (database NABIZ)
   ▼
SQL Server ─────────────────────────────────────────►  Power BI (management report)
   ▲   │
   │   ▼
src/nabiz/simulation (SimPy) ◄─► src/nabiz/optimization (OR-Tools CP-SAT, weekly re-planning)
   │
   ▼
src/nabiz/api (FastAPI, API-first, OpenAPI)  ──►  frontend/ (React + Vite + TS, mobile-first)
```

Principles:
- **Raw data is processed once.** Everything downstream works on small per-flight tables.
- **Predictions are precomputed** for every engine and flight (out-of-fold, D-019). The simulation looks them up instead of running models → fast and leak-free.
- **API-first.** The React UI, Power BI and any future client (mobile app, 3D view) use the same data/API; no business logic in the frontend.
- **Configuration over code.** All parameters in `config/*.toml` (D-018, D-020).
- **Reusable core.** Simulation and optimization modules depend on plain data classes, not on N-CMAPSS specifics.

## 2. Time model

- **Day 0 = fixed snapshot** ("today"), generated from the base seed (D-015, snapshot range in config).
- **Time advance (UI control +1 day / +1 week / reset):** stateless. The API receives `day=N`; the simulation runs
  from day 0 to N with the recommended (optimized) policy on the base seed and returns the fleet state.
  Results are cached per `(scenario parameters, policy, seed, day)`. Reset = day 0. No mutable state is stored,
  so concurrent users cannot interfere. Limitation (v1): the recommended plan is applied automatically; manual
  approval of individual actions is post-v1.

## 3. Simulation (SimPy)

Daily-resolution discrete-event model per base:
- **Flights:** each aircraft flies according to base tempo. Each flight advances both engines by one N-CMAPSS flight
  (replay of the real trajectory, D-017). An engine that reaches its last flight fails in service → unscheduled removal.
- **Maintenance:** engine changes need one bay and one technician team; durations from config.
- **Depot:** removed engines enter overhaul; module kits required by the *predicted* fault mode are consumed or ordered (lead time).
- **Replacement engines:** drawn from the depot pipeline.

**Stochastic elements** (needed for meaningful replications):
| Element | Distribution [assumption] |
|---|---|
| Sorties per aircraft per day | Poisson around base tempo |
| Kit lead time | lead time × lognormal factor (mean 1) |
| Replacement engine choice | random draw from available pipeline engines |

**Replications and fair comparison:** both policies run with the **same list of seeds** (common random numbers).
Results are reported as mean and 5–95 % range per KPI, plus the **paired difference** (optimized − rule-based) per seed.
- UI: default 10 replications, solver time limit per weekly plan, target response ≤ ~30 s.
- Phase 3 report: 30 replications, run offline.

## 4. Maintenance policies

| Policy | Logic |
|---|---|
| **Rule-based (baseline)** | Each week: every engine that will be *Critical* (K4) before the next planning run (`days_left ≤ critical_days + plan_interval`, D-041) is scheduled at the first free bay/team day at its base, in order of `days_left`. Kits are ordered after they are consumed (reactive). |
| **Optimized (recommended)** | Each week, per base, CP-SAT over a 30-day horizon chooses a removal day or "not in horizon" per engine. Constraints: change capacity per day (ongoing work included), spare engines (on hand + expected overhaul returns), one change per aircraft per day. Objective: expected cost = failure probability × (unscheduled cost + expected spare wait) + (1 − failure probability) × (scheduled cost + wasted-life cost). Failure probability combines the RUL interval (bound exceedance measured on out-of-fold data, D-045) with Poisson sorties. **Predictive kit pre-ordering** (D-048): kits for the predicted fault mode are ordered when a removal is planned within the next week. |

Ablation variants (report only): rule-based + pre-ordering, optimized without pre-ordering.
Both policies see only predictions (`RUL_low`, `RUL_mid`, predicted fault mode), never ground truth.
In the simulation, overhaul consumes kits of the **true** fault mode (revealed at teardown, D-040).

## 5. Data model (SQL Server, draft)

| Table | Key columns | Notes |
|---|---|---|
| `base` | base_id, name, flight_class, required_ready_fraction | from config |
| `aircraft` | aircraft_id, base_id, tail_number | fictional tail numbers |
| `engine` | engine_id, source_subset, source_unit, flight_class, total_flights | `true_fault_mode` kept in a separate evaluation table, not exposed by the API as diagnosis |
| `engine_flight` | engine_id, flight_no, selected sensor summaries | for trend charts |
| `prediction` | engine_id, flight_no, rul_low, rul_mid, rul_high, p_fan … p_lpt, predicted_fault | out-of-fold |
| `prediction_explanation` | engine_id, flight_no, rank, feature, shap_value | top-k SHAP |
| `module_kit` | kit, initial_stock, lead_time_days, kit_cost | from config |
| `scenario` | scenario_id, name, params_json, created_at | params validated (D-020) |
| `scenario_run` | run_id, scenario_id, policy, seed | one row per replication |
| `kpi_daily` | run_id, day, base_id, ready, assigned, readiness, … | K1–K10 inputs |
| `maintenance_event` | run_id, day, engine_id, aircraft_id, event_type, kit, cost | |
| `planned_removal` | run_id, plan_week, engine_id, planned_day | plan snapshots |

Power BI reads read-only views `dbo.vw_pbi_*` (`src/nabiz/db/schema_powerbi.sql`): daily tables are aggregated per week over seeds, so the model stays small (about 10k rows). See `powerbi/README.md`.

## 6. API (FastAPI)

Run: `uvicorn nabiz.api.main:app --app-dir src` → OpenAPI docs at `/docs`. All `day` parameters are stateless (D-023, D-053).

| Method | Path | Purpose | User scenario |
|---|---|---|---|
| GET | `/health`, `/meta` | liveness; horizon, thresholds, labels | – |
| GET | `/fleet/summary?day=` | readiness per base and fleet, risk counts, critical backlog, parts risk, readiness trend | 1, 5 |
| GET | `/engines?day=&base=&risk=&include_uninstalled=` | engines with risk class, RUL interval, diagnosis, parts-risk flag, top SHAP reasons, assumed hours per flight (v1.4, D-081) | 1, 6 |
| GET | `/engines/{id}?day=` | RUL interval history, sensor trends, top-5 reasons, fault probabilities, required kits | 2, 6 |
| GET | `/plan?day=&policy=` | 30-day removal plan (optimized or rule-based on the same state), capacity load (K5) | 3 |
| GET | `/plan/compare` | annual KPI comparison of both policies (report, 30 seeds) | 3 |
| GET | `/parts?day=` | kit stock, in transit, waiting overhauls, stock history, engines with parts risk | 3 |
| GET | `/scenarios/parameters` | adjustable parameters, defaults, limits | 4 |
| POST | `/scenarios` | run a scenario (10 seeds × 2 policies), store summaries, compare with baseline | 4 |
| GET | `/scenarios`, `/scenarios/{id}` | stored scenarios (report and user) | 4, 5 |
| GET | `/analysis/stock-investment?lead_time_factor=` | service level vs stock investment and readiness | 4 |
| GET | `/alerts?day=` | at most 5 priority alerts, grouped and sorted, each with a link (v1.1, D-067) | 1 |
| GET | `/model/alert-accuracy` | out-of-fold accuracy of the risk classes, warning time and early alarms (v1.1, D-068; v1.4, D-082) | 2 |
| GET | `/scenarios/compare?ids=` | 2 to 4 saved scenarios side by side (v1.1, D-069) | 4 |
| GET, POST | `/work-orders`, `/work-orders/{id}`, `/work-orders/{id}/actions` | work orders and their decision log (v1.2, D-071) | – |
| GET | `/fleet/manager-summary?day=` | manager summary: today, last 30 days, risk, actions, outlook (v1.2, D-072) | 5 |
| POST | `/scenarios/shock` | shocks with start, duration and severity, compared with normal conditions on the same seeds (v1.2, D-073) | 4 |
| POST | `/assistant/ask` | plain-language question answered with read-only tools; sources and number check in the answer (v1.3, D-075) | 1–5 |
| GET | `/assistant/status` | whether a model is configured; provider type and model name, never the key (v1.3) | – |

`POST /scenarios` also accepts `save: false` (compute without storing), used by the assistant. The assistant
(`src/nabiz/assistant/`) calls the route functions in-process; it has no write path. Design and evaluation:
`docs/assistant_design.md`, `docs/assistant_eval.md`.

The daily briefing (`/briefing` in the UI, v1.4, D-083) adds no endpoint: it reads the fleet summary, alerts, engines,
work orders and parts, and prints through the browser. The UI is installable as an app (web manifest, no service
worker, D-078).

Ground truth is never returned (tested in `tests/test_api.py`).

## 7. Storage formats
- Per-flight features and predictions: **CSV** (small; avoids adding `pyarrow`).
- Models: `joblib` (ships with scikit-learn); PyTorch LSTM: `torch.save`.
- `artifacts/` and `data/` are git-ignored.

## 8. Deployment (Phase 5)
Docker Compose: SQL Server (Linux container), API, frontend. The image/bundle ships **processed data and trained models**,
not the 28 GB raw data. Raw download (`scripts/download_ncmapss.py`) and full rebuild are documented in the README.
Power BI Desktop is Windows-only; the report is a PBIP project (`powerbi/Nabiz.pbip` English, `powerbi/Nabiz.TR.pbip` Turkish, one shared model; text files generated by `scripts/build_powerbi.py`) opened separately (documented limitation).

## 9. Folder structure

```
nabiz-fleet-readiness/
├── config/            # data.toml, fleet.toml, kpi.toml
├── data/              # raw/, processed/ (git-ignored)
├── artifacts/         # models, predictions (git-ignored)
├── docs/              # architecture, decisions, data_sources, data_exploration, fleet_assumptions, kpi_definitions, model_report
├── scripts/           # download, verify, explore, pipeline entry points
├── src/nabiz/
│   ├── ml/            # features, models, explain
│   ├── fleet/         # fleet generation
│   ├── simulation/    # SimPy model
│   ├── optimization/  # policies (rule-based, CP-SAT)
│   ├── db/            # SQLAlchemy models, loaders
│   └── api/           # FastAPI app
├── frontend/          # React app
├── powerbi/
├── tests/
└── docker/
```

## 10. Testing strategy
- **Data:** integrity (checksums), schema and unit counts, no engine in both train and test of a fold.
- **ML:** no leakage (fold assignment), interval coverage computed on held-out folds.
- **Simulation sanity:** zero failures with unlimited capacity and perfect foresight; readiness falls when tempo rises;
  determinism (same seed → same result).
- **Optimization:** plans respect capacity and kit constraints.
- **API:** contract tests for each endpoint.
