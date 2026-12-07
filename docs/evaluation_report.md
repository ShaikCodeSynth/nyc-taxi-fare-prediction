# Evaluation & Explainability Report (Stage 08)

| Item | Value |
|---|---|
| Project | NYC Taxi Fare Prediction (upfront fare at booking time) |
| Stage | 08 - Evaluation & Explainability (CRISP-DM phase 5) |
| Model | `lightgbm_huber` (selected in Stage 07, `models/selected_model.json`) - **not changed after the test** |
| Test month | March 2016, **11,845,326** clean trips, never used before this stage |
| Drift month | January 2015, 12,332,504 trips (fixed random sample of 1,000,000, seed 42) |
| Scripts | `scripts/run_stage_08_test_scoring.py` (4,965 s, run **once**) · `scripts/run_stage_08_evaluation.py` (1,087 s) |
| Logs | `logs/stage_08_test_scoring.log` · `logs/stage_08_evaluation.log` |
| Evidence | `reports/tables/stage_08_*.csv` (7 tables) · `reports/figures/stage_08_*.png` (7 charts) · `models/test_evaluation.json` |

---

## 1. Summary

| Question | Answer |
|---|---|
| Does the model meet the Stage 01 targets on unseen data? | **Yes - 7 of 7** (baseline: 3 of 7) |
| Average quote error | **$1.19** per trip (baseline $2.10: **43.4% lower**, target >= 25%) |
| Quotes within ±$2.50 | **89.5%** (target >= 80%) |
| Same quality as during development? | **Yes** - validation week $1.170, test month $1.189 |
| Stable over time (drift check D-5)? | **Passed** - January 2015 MAE only **+0.4%** above the test month (limit +20%) |
| Where is it weakest? | Newark (EWR) and LaGuardia trips, 5-10 mile trips, and the 557 trips over 20 miles |
| What drives a quote? | Straight-line distance (about $5.66 per quote on average), then hour and location |
| Vendor 1 bias (D-6)? | No accuracy problem: Vendor 1 MAE $1.17, Vendor 2 $1.21 |

---

## 2. How the test was kept honest

1. The plan (segments, samples, drift limit) was written in `config.yaml` (`evaluation:`)
   **before** the test month was scored.
2. The test month was scored **once** by `run_stage_08_test_scoring.py`. It then wrote
   `models/test_evaluation.json` (the "score-once guard"); while that file exists the script
   refuses to run (error EVL-001). The dry run on a stand-in month proved the block works.
3. All later analysis reads the **saved predictions**
   (`data/predictions/stage_08_test_predictions.parquet`); the test month is not scored again.
4. The model was not changed after the test.
5. `VendorID` and `trip_distance` were added to the feature files only as evaluation columns.
   Tests prove that no model ever receives them (`trip_distance` would be leakage).

---

## 3. Test results (Step 2)

Table: `stage_08_test_metrics.csv` · Charts: `stage_08_01_predicted_vs_actual.png`,
`stage_08_02_error_distribution.png`

| Metric | Validation week (Stage 07) | **Test month** | Baseline (test) | Target | Met |
|---|---:|---:|---:|---|:---:|
| MAE | $1.170 | **$1.189** | $2.100 | <= $2.00 | ✓ |
| RMSE | $2.350 | **$2.378** | $3.371 | <= $3.50 | ✓ |
| Median error | $0.657 | **$0.674** | $1.477 | <= $1.25 | ✓ |
| R² | 0.942 | **0.943** | 0.886 | >= 0.85 | ✓ |
| Within ±$2.50 | 89.7% | **89.5%** | 74.8% | >= 80% | ✓ |
| Over-quote > $5 | 0.21% | **0.21%** | 1.73% | <= 5% | ✓ |
| Under-quote > $5 | 2.82% | **2.83%** | 5.87% | <= 5% | ✓ |
| Gain over baseline | 43.6% | **43.4%** | - | >= 25% | ✓ |

**Findings**

1. The test result is almost the same as the validation result (MAE +$0.02). The model was
   not over-tuned to the validation week.
2. The error distribution is much narrower than the baseline's: half of all quotes are within
   about $0.70 of the meter fare.
3. **Under-quotes are more common than over-quotes.** Error percentiles: 1% at -$8.28,
   5% at -$3.63, median +$0.01, 95% at +$1.68, 99% at +$3.04. The average error is -$0.40.
   Big under-quotes happen when a trip takes much longer than expected (traffic), which no
   booking-time feature can know. For the customer an under-quote is good; for the operator
   it is lost revenue - see section 8.

---

## 4. Where the model is right or wrong (Step 3)

Table: `stage_08_error_by_segment.csv` (every number on **all** 11.8M test trips)

### 4.1 By distance - chart `stage_08_03_error_by_distance.png`

| Straight-line miles | Trips | Mean fare | MAE | Bias | Within ±$2.50 |
|---|---:|---:|---:|---:|---:|
| 0-1 | 4,335,202 | $6.40 | $0.92 | -$0.32 | 94.0% |
| 1-2 | 3,768,190 | $9.88 | $1.05 | -$0.31 | 92.0% |
| 2-3 | 1,497,156 | $14.04 | $1.32 | -$0.40 | 87.5% |
| 3-5 | 1,154,467 | $19.49 | $1.65 | -$0.54 | 81.6% |
| 5-10 | 771,776 | $31.31 | **$2.42** | -$0.88 | **69.2%** |
| 10-20 | 317,978 | $51.97 | $1.19 | -$0.37 | 86.8% |
| 20-100 | 557 | $96.85 | **$17.38** | -$15.57 | 16.2% |

- Errors grow with distance up to 10 miles: longer trips meet more traffic.
- 10-20 miles is **easier** again: 84% of these trips start or end at JFK, and 73% pay the flat $52 fare.
- The 557 trips over 20 miles (0.005%) are badly under-quoted. They are rare out-of-town
  trips with negotiated or special-rate fares; the model has almost no examples of them.

### 4.2 By hour - chart `stage_08_04_error_by_hour.png`

MAE is lowest at 6:00 ($0.82) and highest in the daytime (9:00-17:00, about $1.30-$1.36).
**Every hour stays above the 80% target** (lowest: 86.6% at 10:00-11:00). The baseline
misses the target in 23 of 24 hours.

### 4.3 By day type

| Day type | Trips | MAE | Within ±$2.50 |
|---|---:|---:|---:|
| Weekday | 8,722,434 | $1.22 | 88.9% |
| Weekend | 3,122,892 | $1.10 | 91.2% |

### 4.4 Airports, vendor and GPS noise - chart `stage_08_05_error_by_group.png`

| Group | Trips | MAE | Bias | Within ±$2.50 |
|---|---:|---:|---:|---:|
| Newark (EWR) | 17,525 | **$3.98** | -$1.93 | **51.6%** |
| LaGuardia (LGA) | 436,922 | **$2.44** | -$0.99 | **69.2%** |
| JFK | 333,433 | $1.25 | -$0.45 | 87.6% |
| Not an airport | 11,057,446 | $1.13 | -$0.36 | 90.4% |
| Vendor 1 | 5,489,848 | $1.17 | -$0.36 | 89.8% |
| Vendor 2 | 6,355,478 | $1.21 | -$0.41 | 89.3% |
| Straight line > meter route | 221,158 | $1.03 | +$0.46 | 94.2% |
| Normal | 11,624,168 | $1.19 | -$0.40 | 89.4% |

- **Airports:** JFK is learned well (flat fare). **Newark and LaGuardia miss the 80% band.**
  Newark trips leave New York State (metered fare plus extra charges); LaGuardia trips are
  metered and often slow. Together they are 3.8% of trips.
- **Vendor (D-6):** the cleaning removed more Vendor 1 trips (Stage 05), but the model is
  **not less accurate** for Vendor 1. Decision D-6 (document only) is confirmed.
- **Straight line longer than the meter route** (the 1.83% Stage 06 note): these trips are
  quoted **better** than average. No new cleaning rule is needed.

---

## 5. What drives the quote (Step 4)

Tables: `stage_08_feature_importance_gain.csv`, `stage_08_feature_importance_shap.csv` ·
Chart: `stage_08_06_feature_importance.png`

**SHAP values** split every quote into a starting value ($11.95, the average quote) plus one
dollar amount per feature. They were computed by LightGBM itself (`pred_contrib`) on a fixed
random sample of 5,000 test trips; for every trip they add up exactly to the quote (checked).

| Feature | Mean \|SHAP\| per quote | Share of gain |
|---|---:|---:|
| haversine_miles | **$5.66** | 82.9% |
| hour | $0.58 | 1.9% |
| dropoff_latitude | $0.42 | 3.5% |
| pickup_longitude | $0.40 | 3.6% |
| dropoff_longitude | $0.38 | 3.5% |
| pickup_latitude | $0.30 | 2.6% |
| day_of_week | $0.27 | 0.9% |
| airport flags (6) | $0.00-$0.04 each | < 0.5% each |
| is_weekend | $0.03 | 0.1% |

- **Distance** decides most of the price, as the meter does.
- **Hour** is second by SHAP: traffic changes the price of a mile (Stage 05, Q2).
- **Coordinates** carry location effects - including the airports, which is why the six
  airport flags add very little on their own.
- **Stability:** the two halves of the sample (2,500 trips each) give the same order for the
  top 11 features; the largest difference is $0.31 (on distance, about 5%).

---

## 6. Drift check (Step 5, decision D-5)

Table: `stage_08_drift_check.csv` · Chart: `stage_08_07_drift_check.png`

| Model | MAE March 2016 (test, all trips) | MAE January 2015 (1M sample) | Change | Limit | Result |
|---|---:|---:|---:|---:|---|
| **Selected** | $1.189 | $1.194 (±$0.004) | **+0.4%** | +20% | **PASSED** |
| Baseline | $2.100 | $1.961 (±$0.005) | -6.6% | - | (reference) |

The model is just as accurate on a month one year earlier. This matches Stage 05 (Q5): fares
per mile changed only about 2% between 2015 and 2016. Scoring all 12.3M drift trips would take
about 80 minutes; a fixed random sample of 1,000,000 gives the MAE to ±$0.004 (95%), far
finer than the limit (about $0.24).

---

## 7. Decisions recorded in this stage

| # | Decision | Why |
|---|---|---|
| E-1 | Add `VendorID`, `trip_distance` as evaluation-only columns (approved) | Needed for D-6 and the Stage 06 note; tests keep them out of the model |
| E-2 | SHAP on 5,000 trips instead of 100,000 | 0.1-0.2 s per trip with 10,000 trees; stability checked |
| E-3 | Drift MAE on a 1,000,000-trip sample (user asked for speed) | ±$0.004 precision; the test MAE stays on all trips |
| E-4 | Model accepted for deployment (Stage 09) | 7/7 targets on unseen data, drift passed |

---

## 8. Known limitations and recommendations

1. **Newark and LaGuardia** miss the ±$2.50 band (51.6% and 69.2%). Recommendation for a
   later version: show a wider price range for these trips, or add their extra charges as a
   rule.
2. **Trips over 20 miles** (557 per month) are under-quoted by about $16. Recommendation:
   do not quote above 20 miles straight-line; ask for a manual price.
3. **Under-quotes in traffic:** 2.8% of quotes are more than $5 too low (target <= 5%, met).
   Live traffic data would help, but it is not available at booking time in this data.
4. **Batch scoring is slow** with 10,000 trees (about 7 minutes per million trips). One quote
   is fast (milliseconds), which is what the app in Stage 09 needs; latency is measured there.
5. **One test month** (March 2016). The drift check adds a second month (January 2015).

---

## 9. What goes to Stage 09 (Deployment)

- Model `models/lightgbm_huber.txt` and its record `models/selected_model.json`.
- The 14-feature recipe (`features/build_features.py`): the app must build the same features
  from a pickup point, a dropoff point and a time.
- Limits for the app: quotes only inside the Stage 04 coordinate box; a warning for trips
  over 20 miles and for Newark (section 8).
- The latency target from Stage 01: one quote in under 100 ms.
