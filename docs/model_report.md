# Model Report – Phase 1

All numbers are reproducible with `scripts/build_features.py`, `scripts/train_models.py`, `scripts/compare_lstm.py`,
`scripts/literature_checks.py` (seed 42). Raw metrics: `artifacts/metrics.json`.
Hyperparameters were fixed **before** looking at test results; no tuning on test folds.

## 1. Data and evaluation protocol
- **Engines:** 90 unique N-CMAPSS engines (DS01, DS03–DS07, DS08a, DS08c), 6,825 flights. One row per engine and flight.
- **Inputs:** operating conditions (W) and the 14 measured sensors (X_s) only. Health parameters (T) are ground truth and
  excluded; virtual sensors (X_v) are not measurable on a real engine and excluded. Tested in `tests/test_ml.py`.
- **Operating-condition normalization:** per sensor, a gradient-boosting model W → sensor is fitted on each engine's
  **first 10 flights** (assumed healthy; earliest degradation onset in the data is flight 15). Features are residuals
  (measured − expected), minus the engine's own baseline, aggregated per flight (mean, std, cruise mean),
  plus causal history features (rolling means over 5/10 flights, 10-flight slopes). The simulation label `hs` is not used.
  Effect: Spearman correlation of the best sensor (T50) with RUL goes from −0.25 (raw) to −0.78 (residual).
- **Protocols:**
  - **Out-of-fold (OOF), 5 folds:** engine-level, stratified by fault mode; engines sharing the same flight-condition
    profile are kept in one fold. These predictions feed the fleet (D-019).
  - **Official split:** the dataset's own dev/test units, for comparison with literature.
- **Target:** RUL in flights, uncapped.

## 2. RUL results

| Model | OOF RMSE | OOF MAE | OOF NASA score | Official RMSE | Official MAE |
|---|---|---|---|---|---|
| Age only (mean life − flights flown) | 13.5 | 11.2 | 2.36 | 12.0 | 10.2 |
| Ridge regression | 10.6 | 8.6 | 1.60 | 10.4 | 8.2 |
| LSTM (20-flight window) | 9.4 | 7.0 | 1.26 | – | – |
| **XGBoost** | **8.2** | **6.0** | **0.98** | **7.5** | **5.4** |
| XGBoost quantile (median) | 8.6 | 6.3 | 1.00 | 7.7 | 5.6 |

NASA score is reported as the mean per prediction (lower is better; late predictions are penalized more).

**Where decisions are made (true RUL ≤ 20 flights):** XGBoost RMSE **3.9** (OOF) / 4.1 (official), MAE 2.3 / 2.2.
Error grows with distance to failure (figure below): early in life the remaining life is mostly unknowable from sensors.

RMSE by flight class (OOF): class 1: 7.6, class 2: 8.9, class 3: 8.1.

![RUL examples](figures/rul_examples.png)
![Error and coverage by true RUL](figures/error_coverage_by_rul.png)

**LSTM vs XGBoost:** the LSTM is worse on all metrics (last-20 RMSE 5.5 vs 3.9). With 90 engines the dataset is small
for a recurrent model, and the hand-built history features already give XGBoost the temporal context.
The LSTM is kept as a comparison only, as planned.

## 3. Uncertainty
XGBoost quantile regression (10th, 50th, 90th percentile) with conformalized quantile regression (CQR): 25 % of the
training engines are held out for calibration within each fold.

| | Target | OOF | Official split |
|---|---|---|---|
| Coverage of 80 % interval | 0.80 | **0.82** | 0.92 |
| Mean width (flights) | – | 20.8 | 24.1 |
| Coverage, true RUL ≤ 20 | – | 0.94 | 0.96 |
| Conservative bound above true RUL ("late") | ≈ 0.10 | 0.075 | 0.029 |

Coverage is close to target overall but **not uniform**: over-covered near end of life, under-covered (0.71) when
true RUL > 60.

**Finding – late bounds near end of life.** In the last 10 flights the conservative bound is late for about 5 % of
flights, concentrated in a few engines (fan and multi-module fault modes; e.g. DS08a u12, DS04 u3 late on every one of
their last 10 flights). These engines degrade differently from the engines the model was trained on.
The decision layer must therefore not treat the bound as a guarantee; Phase 3 evaluates the effect of the chosen
quantile (`config/kpi.toml`, `rul_lower_quantile`) on unscheduled removals versus wasted life.

## 4. Fault-mode diagnosis
XGBoost classifier on the same features, trained on degradation-phase flights (`hs = 0`, label used in training only),
7 classes.

| | OOF | Official split |
|---|---|---|
| Macro-F1 | **0.78** | 0.76 |
| Accuracy | 0.80 | 0.77 |

Accuracy by flights since degradation onset (OOF): 0–9: 0.77, 10–19: 0.80, 20–39: 0.84, 40+: 0.76.

![Fault confusion](figures/fault_confusion.png)

Fan, HPC and the five-module mode are separated well. **LPT alone is the weakest class** (≈ 0.44 recall), confused with
HPT and HPT+LPT, which leave similar signatures on the turbine side. The UI shows class probabilities, not a single
verdict, and the logistics layer can request kits for the top two candidates when confidence is low.

## 5. Explainability (SHAP)
TreeSHAP contributions are computed out-of-fold for every flight (`artifacts/oof_shap_top5.csv`).
The most important features are T50 and T48 residuals (temperatures after the turbines), their recent trend and slope,
flights flown, and flight class – physically consistent with turbine-side degradation raising exhaust temperatures.

![SHAP global](figures/shap_global.png)

## 5b. Risk-class accuracy (alerts)

How well do the risk classes that drive alerts and plans perform? Measured on the out-of-fold predictions
(6,825 flights, 90 engines), with flights turned into days by each engine's base tempo. Predicted class from the
conservative bound, true class from the true remaining life, same thresholds (Critical ≤ 7 days, Warning ≤ 30 days).
Definitions were fixed before the results were computed (D-068); code: `src/nabiz/ml/alert_accuracy.py`.

| Measure | Value |
|---|---|
| Engines within 7 days of removal already flagged Critical (recall) | **96.1 %** |
| Engines within 30 days already flagged Warning or Critical (recall) | **97.8 %** |
| Engines within 7 days still shown as Normal (late miss) | **0.9 %** |
| Critical flags on engines truly within 30 days | **85.6 %** |
| Critical flags on engines truly within 7 days (precision) | 33.4 % |
| Warning-or-Critical flags truly within 30 days (precision) | 54.2 % |
| Warning time: first Critical flag to removal, mean (median) | **6.8 flights, about 30 days** (6 flights, 28 days) |
| Engines flagged Critical before removal | **86 of 90** (3 of the other 4 were flagged Warning; 1 was not flagged) |
| Early alarms: flights shown Critical with more than 14 days truly left | **42 per 1,000 flights** |

The conservative bound flags early by design: early Critical flags arrive a median 21 days before the engine is due,
while it is already in the Warning window. A late flag costs a failure in service; an early one costs a few flights
of unused life, which the simulation measures as wasted life (K8).

**Warning time and early alarms** (added 2026-12-17, D-082; definitions fixed before computing). *Warning time* is the
true remaining life at the flight where each engine first shows Critical. *Early alarm* counts flights shown Critical
while the true remaining life is more than twice the Critical window (14 days). Every engine in the test data runs to
failure, so a classic false-alarm rate (alerts on engines that never fail) cannot be measured; the early-alarm rate is
the honest substitute: how often the conservative bound raises Critical well before it is needed. Days follow from the
base tempo, so the same 6.8 flights mean about a week at the Training Base and several weeks at the Patrol Base.

## 6. Literature checks (not part of the product)

| Check | Our result | Published reference | Comparable? |
|---|---|---|---|
| N-CMAPSS DS02, official split, XGBoost | RMSE 6.7 (units 11 / 14 / 15: 9.4 / 4.7 / 5.8) | CNN RMSE 9.11 reported in [ENIAC 2022](https://sol.sbc.org.br/index.php/eniac/article/download/22812/22635) | Partly: protocols differ across N-CMAPSS papers (no unified test protocol) |
| C-MAPSS FD001, XGBoost, RUL cap 125, last cycle per test engine | RMSE 18.0, score (sum) 678 | LSTM 14.9, 1D-CNN 17.0 in [arXiv 2604.27234](https://arxiv.org/abs/2604.27234) (cap 130) | Roughly: same range as simple baselines, worse than tuned deep models |

Conclusion: the pipeline produces results in the expected range; no sign of leakage-inflated performance.

## 7. Limitations
- 90 engines; per-class results rest on 10–25 engines each.
- Simulated commercial-engine data; real fleets have sensor noise, maintenance history and missing data not present here.
- Uncertainty intervals are calibrated on average, not per engine; a few engines get late conservative bounds.
- LPT-only faults are hard to distinguish from HPT and HPT+LPT.
- The fault classifier is trained on degradation-phase flights; before onset its output carries no information
  (the UI shows "no fault signature" for healthy engines).

## 8. Artifacts
`artifacts/oof_predictions.csv` (RUL interval and fault probabilities per engine and flight),
`artifacts/oof_shap_top5.csv`, `artifacts/oof_shap_full.csv`, `artifacts/folds.csv`, `artifacts/normalizer.joblib`,
`artifacts/metrics.json`.
