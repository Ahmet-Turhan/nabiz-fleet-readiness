# Decision Log

Format: ID · date · decision · reason. Newest at the bottom.

| ID | Date | Decision | Reason / alternatives |
|---|---|---|---|
| D-001 | 2026-12-12 | Framing: **fictional, military-style fleet** (bases, mission readiness), always labelled "commercial simulation data, fictional fleet". | Fits defence-sector target; honesty rule requires clear labelling. |
| D-002 | 2026-12-12 | Primary engine data: **N-CMAPSS**; C-MAPSS only for an FD001 + XGBoost sanity check. | Realistic flight profiles, fault-mode info, less overused. |
| D-003 | 2026-12-12 | **Fault-mode classifier** added to Phase 1 (predict failing module from sensors). Dataset label used only for training/evaluation. | Showing the ground-truth label as "diagnosis" would be misleading. |
| D-004 | 2026-12-12 | N-CMAPSS obtained from the mohyunho/N-CMAPSS_DL Google Drive mirror; official NASA S3 link returns 403. Integrity cross-checked against a second mirror (CRC32) and the paper. Kaggle cross-check dropped (not needed). | See `data_sources.md`. Avoids a new tool (`kaggle`) and an API key. |
| D-005 | 2026-12-12 | No login in v1. | Demo/portfolio scope; listed as a limitation. |
| D-006 | 2026-12-12 | All `docs/` and README in English. | Portfolio audience. |
| D-007 | 2026-12-12 | Git: repo `nabiz-fleet-readiness`, branch `main`, private until v1.0. Repo-local identity with GitHub noreply e-mail. | E-mail privacy. |
| D-008 | 2026-12-12 | Python env: `.venv` + `requirements.txt` (pinned), Python 3.13. | Same as previous project; simple. |
| D-009 | 2026-12-12 | Database: default SQL Server instance (`localhost`, SQL Server 2025 Developer, Windows auth), separate database for NABIZ. | Already installed; Windows auth avoids storing a password. |
| D-010 | 2026-12-12 | Docker installation deferred to Phase 5. | Only needed for packaging. |
| D-011 | 2026-12-12 | `h5py` added (tool rule 5.4 approved). | Required to read N-CMAPSS HDF5 files; no simpler alternative. |
| D-012 | 2026-12-12 | Data download via a small stdlib-only script that reads the remote zip with HTTP range requests and extracts single files. | Avoids downloading the full 15.8 GB archive; no extra tools (e.g. `gdown`). |
| D-013 | 2026-12-12 | **DS08d excluded**: file is truncated at source (identical CRC32 in both mirrors; padding opens it but HDF5 metadata is corrupt). | No intact copy available. |
| D-014 | 2026-12-12 | **DS02 excluded** from model training and fleet; engine pool = 90 unique engines from DS01, DS03–DS07, DS08a, DS08c. DS02 kept only as a literature benchmark (like C-MAPSS FD001). | DS02 duplicates DS01/DS03 engines (cropped above ~10,000 ft) with a conflicting split → double counting and leakage. Approved by user. |
| D-015 | 2026-12-12 | Fleet: fictional twin-engine airlift/tanker/patrol aircraft; 3 bases mapped to N-CMAPSS flight classes (Training Base = Fc1, Airlift Base = Fc2, Patrol Base = Fc3); 34 aircraft, 68 installed engines, 22 depot-pipeline engines. | Consistent with commercial-turbofan data; uses each engine's real flight profile. |
| D-016 | 2026-12-12 | No time scaling: 1 dataset flight = 1 sortie ("accelerated degradation"), stated in README and fleet_assumptions.md. | Keeps the planning layer busy (~1–2 removals/week) and the mapping transparent. |
| D-017 | 2026-12-12 | Future degradation = replay of real N-CMAPSS trajectories; replacement engines start their own trajectory from flight 1. | No invented degradation curves. |
| D-018 | 2026-12-12 | All fleet parameters in `config/fleet.toml`, changeable by the scenario engine; values without a source marked [assumption]. Costs in relative units. | User requirement; honesty rule. |
| D-019 | 2026-12-12 | Fleet-engine predictions are out-of-fold (group k-fold, flight-profile aware where possible). | Prevents leakage into the fleet view. |
| D-020 | 2026-12-12 | Parameters split into scenario-adjustable and fixed data settings; scenarios validated (engine capacity per flight class); a fixed seed list is shared across scenarios and policies (see D-025). | Prevents invalid scenarios and keeps comparisons fair. |
| D-021 | 2026-12-12 | Whole user interface in English. | Portfolio consistency with docs. |
| D-022 | 2026-12-12 | KPI set K1–K10 approved; risk thresholds 7 / 30 days on conservative `days_left`; parts-risk flag (K4b); each KPI marked Live or Sim only. | Shared definitions for all layers; links diagnosis to logistics. |
| D-023 | 2026-12-12 | "Today" = fixed day-0 snapshot; UI time control (+1 day / +1 week / reset) implemented statelessly (`day=N`, cached deterministic simulation). Recommended plan applied automatically while advancing. | Low cost, no mutable state, reproducible demo. Manual action approval is post-v1. |
| D-024 | 2026-12-12 | Scenarios = simulation with weekly re-planning; optimized (CP-SAT) and rule-based policies run side by side. | Matches how planners work; covers user scenarios 3 and 4 with one mechanism. |
| D-025 | 2026-12-12 | Simulation is stochastic (sorties, lead times, replacement engine); policies compared with common random numbers; KPIs reported as mean, 5–95 % range and paired difference. UI: 10 replications (~30 s target); Phase 3 report: 30 replications offline. | Single runs can be luck; deterministic sim would make replications meaningless; keeps UI responsive. |
| D-026 | 2026-12-12 | Processed data and trained models shipped in Docker; raw data rebuild documented. Per-flight data stored as CSV (no `pyarrow`). | Fast install; avoids extra dependency. |
| D-027 | 2026-12-12 | UI direction: dark "Console" theme (graphite surfaces, hairline panels, amber = person/plan/primary action, blue = measurement); all colours as design tokens in `tokens.css`; signature view = readiness runway. Mockup: `docs/design/mockup/`. | Original, operations-centre feel; light theme can be added as one token block. |
| D-028 | 2026-12-12 | Screens: Fleet overview, Engine detail, Maintenance plan, Parts & inventory (separate screen, parts-risk badges also on overview and engine detail), Scenario lab; global sim-day control in the top bar. | Parts visibility is core to the control-tower role. |
| D-029 | 2026-12-12 | Chart library: **visx** (tool rule 5.4 approved). Maintenance status and version to be verified before install in Phase 4. | Low-level primitives needed for custom charts (runway); Recharts too template-like, ECharts' theming does not fit CSS tokens. |
| D-030 | 2026-12-12 | Feature pipeline: per-sensor W→sensor normalizer fitted on each engine's first 10 flights (label-free baseline), residuals minus engine baseline, per-flight aggregates + causal history features. Inputs W + X_s only. | Removes operating-condition effects (T50 |ρ| 0.25 → 0.78); realistic (engine history is known), avoids `hs`. |
| D-031 | 2026-12-12 | Uncertainty: XGBoost quantile (10/50/90) + CQR calibration on 25 % held-out training engines. | Coverage measured 0.82 OOF vs 0.80 target; no extra library. |
| D-032 | 2026-12-12 | Fault classifier trained on degradation-phase flights; UI shows probabilities. | No signal before onset; LPT-only is weak (≈0.44 recall). |
| D-033 | 2026-12-12 | Final models trained on all 90 engines saved to `artifacts/models.joblib`; the fleet uses out-of-fold predictions. | Reusable for new data; fleet view stays leak-free. |
| D-034 | 2026-12-12 | LSTM kept as comparison only (worse than XGBoost on all metrics). | Planned scope; small data favours XGBoost. |
| D-035 | 2026-12-13 | Late conservative bounds near end of life are not patched in the model; Phase 3 compares `rul_lower_quantile` levels (e.g. 0.10 vs 0.05) in simulation (unscheduled removals vs wasted life). | Risk appetite is a decision-layer choice; user approved. |
| D-036 | 2026-12-13 | Schema source of truth is `src/nabiz/db/schema.sql` (plain T-SQL); Python uses SQLAlchemy + pyodbc only to connect and load. No migration tool in v1. | Readable for the user and Power BI; re-runnable script is enough for v1. User approved. |
| D-037 | 2026-12-13 | Ground truth (total life, true fault mode, onset) stored only in `engine_truth`. | Operational tables contain only what a real system would know. |
| D-038 | 2026-12-13 | `.env` read by a tiny built-in parser (no python-dotenv); Windows auth by default, SQL auth via `NABIZ_DB_USER/PASSWORD` for Docker. | Avoids a dependency; secrets never in code. |
| D-039 | 2026-12-13 | Snapshot life range changed from 10–90 % to 2–98 %. | Steady-state fleet covers the whole life; 10–90 % left AIR/PAT with no Warning/Critical engine on day 0. User approved (option B). |
