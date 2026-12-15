# Changelog

All data in NABIZ is simulated. Database and API field names are unchanged in 1.1; only labels changed.

## [1.1.0] – unreleased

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
