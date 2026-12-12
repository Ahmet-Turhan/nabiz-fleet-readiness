# Data Exploration – N-CMAPSS

Script: `scripts/explore_ncmapss.py`. First pass on **DS02** (other subsets to follow).

## DS02 at a glance

| Item | Value |
|---|---|
| Rows | 5,263,447 dev + 1,253,743 test, no missing values |
| Units | dev 2, 5, 10, 16, 18, 20 · test 11, 14, 15 |
| Variables | 4 operating conditions (W), 14 measured sensors (X_s), 14 virtual sensors (X_v), 10 health parameters (T), 4 auxiliary (unit, cycle, Fc, hs), RUL (Y) |
| Engine life | 59–89 flights (RUL counts down to 0 at the last flight) |

### Per unit

| Split | Unit | Flight class | Flights | Abnormal (hs=0) from flight | Degraded modules at end of life |
|---|---|---|---|---|---|
| dev | 2 | 3 | 75 | 17 | HPT efficiency |
| dev | 5 | 3 | 89 | 17 | HPT efficiency |
| dev | 10 | 3 | 82 | 17 | HPT efficiency |
| dev | 16 | 3 | 63 | 16 | HPT eff. + LPT eff./flow |
| dev | 18 | 3 | 71 | 17 | HPT eff. + LPT eff./flow |
| dev | 20 | 3 | 66 | 17 | HPT eff. + LPT eff./flow |
| test | 11 | 3 | 59 | 19 | HPT eff. + LPT eff./flow |
| test | 14 | 1 | 76 | 36 | HPT eff. + LPT eff./flow |
| test | 15 | 2 | 67 | 24 | HPT eff. + LPT eff./flow |

### Flight classes

| Class | Flights | Rows per flight (mean) | Max altitude (mean, ft) |
|---|---|---|---|
| 1 | 76 | 2,063 | 12,578 |
| 2 | 67 | 6,470 | 22,103 |
| 3 | 505 | 11,737 | 26,648 |

## Findings and implications

1. **Train/test distribution shift.** Each unit flies a single flight class. All dev units are class 3; test units 14 and 15 are classes 1 and 2, which the model never sees in DS02. Test metrics on DS02 alone will be pessimistic. → Phase 1: combine subsets so all classes appear in training; report per-class metrics.
2. **Short engine lives (59–89 flights).** Real engines run thousands of cycles between shop visits. → Fleet design needs an explicit, documented **time-scaling assumption** (one N-CMAPSS flight ↔ N real flights / days).
3. **Health parameters (T) are ground truth.** They are the simulated degradation itself, so using them as features is target leakage. → Model inputs: W + X_s only (literature standard). X_v (virtual sensors) are not measurable on a real engine; excluded unless decided otherwise.
4. **Fault-mode labels come from T.** The non-zero `*_mod` parameters identify the degraded modules (here: HPT, or HPT+LPT). → Target for the fault-mode classifier (D-003), derived per unit; never shown as a "diagnosis" directly.
5. **`hs` is a coarse label.** It switches from normal to abnormal at a nearly fixed early flight (~16–19 in class 3). Useful as a two-stage target (healthy → degrading), not as a precise onset detector.
6. **Raw sensors are dominated by operating conditions.** Spearman correlation between cruise-mean sensor values and RUL is weak (strongest: T48 −0.30, T50 −0.25). Temperatures after the turbines rising with degradation matches the HPT/LPT fault modes. → Phase 1 feature engineering must **normalize sensors for operating conditions** (e.g. regress sensors on W using healthy flights, use residuals) before windowing/aggregation.
7. **Sampling rate (resolved in Phase 1).** Altitude changes by 4–14 ft per row during climb, consistent with ~1 Hz sampling. Flights in DS01 start and end at ~3,000 ft, so ground and low-altitude segments are not stored (DS02: ~10,000 ft). This explains why rows per flight are lower than the paper's class durations (inference from the data, not stated in the paper).

## All subsets (`scripts/summarize_ncmapss.py`)

DS08d could not be read (truncated at source, see `data_sources.md`). The other 9 files hold **99 unit records**.

| File | Dev | Test | Fault mode (degraded modules) |
|---|---|---|---|
| DS01-005 | 6 | 4 | HPT |
| DS02-006 | 6 | 3 | HPT or HPT+LPT (see duplicate note) |
| DS03-012 | 9 | 6 | HPT+LPT |
| DS04 | 6 | 4 | fan |
| DS05 | 6 | 4 | HPC |
| DS06 | 6 | 4 | LPC+HPC |
| DS07 | 6 | 4 | LPT |
| DS08a-009 | 9 | 6 | fan+LPC+HPC+HPT+LPT |
| DS08c-008 | 6 | 4 | fan+LPC+HPC+HPT+LPT |

Engine life: 48–100 flights (mean 75.5). Flight classes are well spread across subsets (except DS02).

### Finding: DS02 is not a separate fleet of engines
DS02 units have the same flight counts, flight conditions and health-parameter trajectories as units in DS01 / DS03
(DS02 u2, u5, u10 = DS01 u2, u5, u10; DS02 u16, u18, u20 = DS03 u6, u8, u10; DS02 u11, u14, u15 = DS03 u11, u14, u15).
Every DS02 row exists in the corresponding DS01/DS03 flight; DS02 only drops the low-altitude part of each flight (it starts at ~10,000 ft).
The DS02 split also conflicts with DS01 (DS01 unit 10 is *test*, the same engine is *dev* in DS02).
→ Combining DS02 with DS01/DS03 would **double-count engines and leak test engines into training**.
This also explains the lower rows-per-flight in DS02 (finding 7 above).

### Finding: flight profiles are reused across subsets
Different subsets reuse identical flight-condition sequences (e.g. DS05 u8 and DS06 u8 have identical W, different degradation).
→ When splitting data in Phase 1, the same flight profile should not appear in both train and test, otherwise the
operating-condition normalization can be partly memorized. Group-aware splitting will be evaluated in Phase 1.

### Usable engine pool (proposal)
DS01, DS03, DS04, DS05, DS06, DS07, DS08a, DS08c → **90 unique engines**, 7 fault modes, all three flight classes.
