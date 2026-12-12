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
7. **Open question – sampling rate.** Rows per flight imply ~0.6 / 1.8 / 3.3 h at 1 Hz, while the paper describes class durations of 1–3 / 3–5 / 5–7 h. Either the sampling is not 1 Hz or only part of each flight is stored. To be resolved from the paper before Phase 1 (does not block Phase 0).
