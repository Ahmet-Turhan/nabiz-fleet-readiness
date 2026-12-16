# Changelog

All data in NABIZ is simulated. Database and API field names are unchanged since 1.0; new features add tables and endpoints.

## [1.2.0] – 2026-12-16

Decision and operations layer: recommendations become tracked work orders, each role starts on its own screen, and
managers can test sudden shocks. Existing database and API field names are unchanged.

### Added
- **Work orders with a decision log** (`/work-orders`, new tables `work_order` and `decision_log`): opened from an
  alert, the maintenance plan or by hand; open → assigned (bay, day) → completed, or cancelled with a reason; one active
  work order per engine. Every change is logged with role, real time and simulation day. CSV download (D-071).
- **Demo role selector** (planner / manager, labelled as demo, no login) and a **manager summary** screen
  (`GET /fleet/manager-summary`): today's MC rate by base, last 30 days, risk, open actions, yearly outlook. Each role
  starts on its own screen (D-072).
- **Shock test** in the scenario lab (`POST /scenarios/shock`): supplier problem, bay loss and operations surge, up to
  three, each with start day, duration and severity. Daily MC rate with and without shocks on the same simulated
  years, affected period from a paired 95 % significance test, lowest day, NMCM / NMCS, removals and cost. Shocks of
  severity 1 reproduce the normal run exactly (tested). Runs take a few seconds; results are not saved (D-073).
- **Turkish Power BI report** (`powerbi/Nabiz.TR.pbip`) on the same semantic model as the English one, written by the
  same script; tests check both have the same pages, visuals and measures and that no English text is left (D-074).

### Changed
- Power BI: shorter scenario names, MC rate with one decimal everywhere, data labels inside the bars on the base
  chart, smaller table text so all columns fit.
- Desktop navigation always sits on its own row under the top bar.
- Engine-change bays in the simulation are a priority resource (needed for bay-loss shocks); results are unchanged.

### Upgrade
- Docker: `docker compose up` creates the work-order tables and updates the Power BI views on an existing 1.1 database;
  no reload is needed. Without Docker, apply `src/nabiz/db/schema_workorders.sql` (it only creates the two new tables),
  then run `scripts/build_powerbi.py`. Refresh the Power BI report afterwards.

## [1.1.0] – 2026-12-15

Realism and usability: industry terms, a decision on every screen, and measured alert quality.

### Added
- **Priority alerts** on the fleet overview (`GET /alerts`): at most 5, grouped by kind, sorted by severity, each linking
  to the screen where the action is taken (D-067).
- **Risk-class accuracy** measured on out-of-fold predictions (`GET /model/alert-accuracy`, `model_report.md` §5b):
  96.1 % of engines within 7 days of removal already flagged Critical, 0.9 % still shown as Normal (D-068).
- **NMCM / NMCS split** of not-mission-capable aircraft-days: `kpi_daily.nmcm`, `kpi_daily.nmcs` with a check
  constraint, live scenario runs, overview and Power BI (D-066).
- **Scenario lab:** bottleneck sentence (maintenance or supply), MC rate in 9 of 10 simulated years, spare engines per
  base as a scenario parameter, side-by-side comparison of 2 to 4 saved scenarios (`GET /scenarios/compare`), current
  kit-stock target marked on the stock-investment curve (D-069).
- **Plan export:** CSV (UTF-8 with BOM, `;` in Turkish and `,` in English) and a printable A4 layout (D-070).
- **Glossary** of about 25 industry terms (EN/TR) on hover, focus or tap; one-sentence summary at the top of each screen.
- Chart standard: axis titles, exact values on hover, reading notes and legends on every chart.

### Changed
- Terminology: "Mission Capable rate (engine-related)" / "Göreve hazır oranı (motor kaynaklı)"; T50 is shown as
  EGT deviation (D-064). Power BI page *Fleet Readiness* is now *Fleet MC Rate*.
- The top bar shows the simulation day read-only; the time control appears only in demo mode (footer switch or
  `?demo=1`) (D-065).
- Plan and scenario notes lead with where the gain comes from.

### Upgrade
- Docker: `docker compose up` detects a 1.0 database (no `kpi_daily.nmcm`) and reloads the simulation tables, which takes
  about 12 minutes. Scenarios saved from the 1.0 Scenario lab are not kept. Without Docker, re-run
  `scripts/load_simulation.py`. Then refresh the Power BI report.

## [1.0.0] – 2026-12-14

First release: RUL interval model with SHAP and fault diagnosis, simulated fleet in SQL Server, SimPy simulation with a
CP-SAT planner, FastAPI, React operations UI (EN/TR, mobile), Power BI report, Docker Compose setup and CI.
