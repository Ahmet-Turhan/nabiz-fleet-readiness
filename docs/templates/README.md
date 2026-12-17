# Data templates for a real fleet

These CSV files show the **format** NABIZ would need to run on a real fleet instead of N-CMAPSS and the simulated
fleet. They are templates only: every row is an example (`ESN-EXAMPLE-…`), the numbers are placeholders, and NABIZ
has no importer for them yet. See "Using real data" in the main README for how they map onto the pipeline.

| File | One row per | Feeds |
|---|---|---|
| `engines.csv` | installed or spare engine | fleet tables (`engine`, `aircraft`, `base`), the risk list |
| `flight_sensor_samples.csv` | sensor sample during a flight (1 Hz or slower) | feature pipeline, remaining-life and fault-mode models |
| `maintenance_events.csv` | removal, installation or inspection | training labels (remaining life at each flight), shop history |
| `kit_stock.csv` | module kit type | parts screen, simulation and planner |

## Fields

**engines.csv**: `engine_serial` (ESN, unique), `engine_model`, `aircraft_id` and `position` (1 or 2; empty for a
spare or an engine in overhaul), `base_id`, `installed_date` (ISO 8601), `typical_flight_hours` (mean hours per flight,
used to show remaining life in FH), `status` (`installed`, `spare`, `in_overhaul`).

**flight_sensor_samples.csv**: `engine_serial`, `flight_cycle` (the engine's cycle counter, one per flight),
`flight_date`, `sample_time_s` (seconds since engine start). Operating conditions as in N-CMAPSS: `alt_ft`, `mach`,
`tra_pct` (throttle resolver angle), `t2_degR` (fan inlet temperature). The 14 measured channels use the N-CMAPSS
names: `T24`, `T30`, `T48`, `T50` (temperatures, °R), `P15`, `P2`, `P21`, `P24`, `Ps30`, `P40`, `P50` (pressures,
psia), `Nf`, `Nc` (fan and core speed, rpm), `Wf` (fuel flow, pps). A real engine model will have a different channel
set; the models are retrained on whatever channels exist.

**maintenance_events.csv**: `engine_serial`, `event_date`, `flight_cycle_at_event`, `event_type` (`removal`,
`installation`, `inspection`), `removal_reason` (`unscheduled`, `scheduled`, `life_limit`), `modules_found_degraded`
and `kits_used` (semicolon-separated, from fan, LPC, HPC, HPT, LPT), `work_order_ref`.

**kit_stock.csv**: `kit_id`, `on_hand`, `on_order`, `base_stock` (target stock), `lead_time_days`, `unit_cost`
(optional).
