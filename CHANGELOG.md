# Changelog

All data in NABIZ is simulated. Database and API field names are unchanged since 1.0; new features add tables and endpoints.

## [1.4.0] – 2026-12-17

Project close-out: an installable app, a new brand mark, lighter screens, life in flight cycles, alert measures, a daily
briefing, documentation for running on real data, a one-page case study and a new demo video. Existing database and API
field names are unchanged (the API only adds fields).

### Added
- **Install as an app** from Chrome or Edge (PWA manifest and NABIZ icon; opens in its own window). No offline cache:
  the app still needs the running API (D-078).
- **New brand mark** (turbine section and pulse line) for the favicon, app icons, header and video cards; wordmark in
  Space Grotesk (D-079).
- **Remaining life in flight cycles (FC) first**, then flight hours (FH) and days, on the engine screen and the
  briefing; FH uses an assumed hours-per-flight per base, shown on screen. Engine rows add `hours_per_flight` (D-081).
- **Alert measures** in the risk-class accuracy: warning time from the first Critical flag to removal (6.8 flight
  cycles, about 30 days) and early alarms (42 per 1,000 flights), on the overview, the API, the assistant tool and the
  model report (D-082).
- **Daily briefing**: a one-page A4 summary for the morning meeting (MC rate by base with NMCM/NMCS, priority alerts,
  engines at risk, open work orders, kit stock), TR/EN, opened from the overview and saved as PDF from the browser (D-083).
- **Using real data**: README section, CSV templates in `docs/templates/` and an architecture diagram
  (`docs/architecture.svg`).
- **One-page case study** in English and Turkish (`docs/case-study/`, built by `scripts/build_case_study.py`; a test
  checks its numbers against the README).
- **New demo video** (about 6 min, Turkish narration, English subtitles) covering every screen of v1.4.

### Changed
- Screen sentences are shorter and state one data-driven status without repeating the numbers in the cards (D-080).

### Fixed
- Phones: the parts screen no longer scrolls sideways (a hidden table label escaped its scroll box).
- Scenario lab: the stock-investment reading notes sit beside the chart instead of leaving an empty cell.
- The PWA manifest is served with its content type.

### Removed
- Unused code (`as_frame`, the `Meta` type) and the design tool's `.hallmark/salt` file from the repository.

## [1.3.0] – 2026-12-16

NABIZ assistant: plain-language questions in English or Turkish, answered only from NABIZ's own data, with every
number checked against the data used. Existing database and API field names are unchanged.

### Added
- **Assistant side panel** (top-bar button; full screen on phones): question log with the simulation day, the answer,
  the number-check result and the tools and API paths used; suggested questions; follow-up questions use the last
  three answers, kept only in the browser tab (D-076).
- **`POST /assistant/ask` and `GET /assistant/status`**: OpenAI-compatible client over `httpx` (no new library), 13
  read-only tools wrapping the existing API, at most 4 tool calls per question, out-of-scope questions declined, coded
  errors for a missing key, provider limits, timeouts and an unreachable local model (D-075).
- **Number check**: every number of an answer must appear in that question's tool results (display formats and
  rounding allowed); one rewrite round when one does not; remaining unverified numbers are shown.
- **Local mode**: any OpenAI-compatible server on the same computer, no key needed; `docker/ollama.Modelfile` sets up
  `qwen3:8b` with an 8k context.
- **Evaluation**: `scripts/eval_assistant.py` (30 questions at day 212, automatic scoring, resumable) and
  `docs/assistant_eval.md` (D-077).
- `POST /scenarios` accepts `save: false` to compute a what-if without storing it (default unchanged).

### Changed
- `docker-compose.yml` passes the assistant settings from `.env` to the API container; `requirements-api.txt`
  gains `httpx`, and a test checks the Docker API image lists every package the API imports.

### Upgrade
Optional: add `GROQ_API_KEY` and `NABIZ_LLM_MODEL` (or a local model) to `.env`; see README "Quick start". Without them
the assistant panel says it is not configured.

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
