# Modeling Report (Stage 07)

| Item | Value |
|---|---|
| Project | NYC Taxi Fare Prediction (upfront fare at booking time) |
| Stage | 07 - Modeling (CRISP-DM phase 4) |
| Data | `data/features`, **training months only** (Jan + Feb 2016): 21,617,224 trips |
| Fit part | Trips picked up **before 2016-02-23**: **18,898,552** trips |
| Validation part | Trips picked up **2016-02-23 to 2016-02-29** (last 7 days): **2,718,672** trips |
| Held out | Mar 2016 (test) - **not read** in this stage; used once in Stage 08 |
| Features | The 14 approved booking-time features (`config.yaml`, `features.model_features`) |
| Script | `scripts/run_stage_07_model_training.py` (9,523 s, about 2 h 39 min) |
| Log | `logs/stage_07_model_training.log` |
| Evidence | `reports/tables/stage_07_model_comparison.csv`, `models/selected_model.json` |
| Models | `models/baseline_linear.json`, `models/lightgbm_regression.txt`, `models/lightgbm_huber.txt` |

---

## 1. Summary

| | Value |
|---|---|
| Selected model | **LightGBM, huber objective** (`models/lightgbm_huber.txt`) |
| Selection rule | Lowest MAE on the validation week (`modeling.lightgbm.selection_metric`) |
| Validation MAE | **$1.17** per trip (baseline $2.07: **43.6% lower**) |
| Quotes within $2.50 | **89.7%** (target >= 80%) |
| Stage 01 targets met | **7 of 7** (baseline: 3 of 7) |

The model is chosen on the validation week only. Its real quality is measured **once** on
the unseen test month in Stage 08.

---

## 2. How the data was split

Time decides the split, because the model will always price **future** trips.

```
Jan 1 ........................ Feb 22 | Feb 23 ... Feb 29 || March (test)
            fit (18.9M trips)          | validation (2.7M) || not read here
```

- **Fit**: the models learn from these trips.
- **Validation**: the latest week of the training months. It is used for early stopping and
  for choosing the model. It is never used to learn the trees.
- **Test** (March): stays closed until Stage 08. The setup step checks that no test file is in
  the training files (error MOD-003) and logs `Test Month Read : NO`.
- The split uses the `pickup_date` column added in Stage 06; it is not given to the models.

Code: `src/nyc_taxi_fare/modeling/data.py` (`load_part`). Tests: `tests/unit/test_model_data.py`.

---

## 3. Metrics

Code: `src/nyc_taxi_fare/modeling/metrics.py`. Error = prediction - actual fare
(positive = the customer was quoted too much).

| Metric | Meaning | Target (Stage 01) |
|---|---|---|
| MAE | Average size of the error | <= $2.00 |
| RMSE | Like MAE, but big errors count more | <= $3.50 |
| Median error | Error of the typical trip | <= $1.25 |
| R² | Share of fare variation explained | >= 0.85 |
| Within $2.50 | Share of quotes within $2.50 of the meter fare | >= 80% |
| Over-quote > $5 | Share of quotes more than $5 too high | <= 5% |
| Under-quote > $5 | Share of quotes more than $5 too low | <= 5% |
| Gain over baseline | MAE reduction vs the baseline | >= 25% |

---

## 4. Baseline (decision D-1)

A straight line on the straight-line (haversine) distance, fitted by least squares on all
18.9M fit trips. Code: `src/nyc_taxi_fare/modeling/baseline.py`.

**fare = $4.13 + $3.92 x straight-line mile**

The slope is higher than the Stage 05 line ($2.71 per **meter** mile) because a straight
line is shorter than the real route (median ratio 1.31, Stage 06).

The baseline meets 3 of 7 targets (MAE $2.07, within $2.50: 75.3%). It is the bar every
other model must beat.

---

## 5. Step 4 - choosing the LightGBM objective (2M-trip sample)

Three loss functions were tried on a fixed random sample of 2,000,000 fit trips (seed 42),
each with early stopping on validation MAE.

| Objective | What it minimises | Trees | Time | Validation MAE | Result |
|---|---|---:|---:|---:|---|
| `regression` | Squared error | 1,188 | 87 s | $1.31 | 7/7 targets |
| `regression_l1` | Absolute error | - | stopped after ~11 min | - | **Dropped: too slow** |
| `huber` | Squared below $0.90, absolute above | 3,000 (cap) | 220 s | **$1.23** | 7/7 targets |

- `regression_l1` was stopped after about 11 minutes with no result (more than 7 times the
  `regression` time). LightGBM re-fits every leaf as a median for this loss.
- `huber` hit the 3,000-tree cap, so the cap was raised to 10,000 for the full run.

Config changes approved after Step 4: `objectives: [regression, huber]`,
`n_estimators: 10000`, `alpha: 0.9` (huber threshold, LightGBM default, now pinned).

---

## 6. Full training run (all 18.9M fit trips)

LightGBM settings (`config.yaml`, `modeling.lightgbm.params`): learning rate 0.1,
255 leaves, at least 100 trips per leaf, 90% of features and 80% of trips per tree,
early stopping after 50 trees without a better validation MAE, seed 42.

Each model was trained in its own fresh process (the Stage 04 lesson).

### 6.1 Results on the validation week (2,718,672 trips)

| Model | Trees | MAE | RMSE | Median error | R² | Within $2.50 | Over > $5 | Under > $5 | Targets met |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline (line) | - | $2.074 | $3.320 | $1.458 | 0.885 | 75.3% | 1.69% | 5.81% | 3/7 |
| LightGBM regression | 4,382 | $1.245 | **$2.328** | $0.777 | **0.943** | 89.3% | 0.54% | **2.39%** | 7/7 |
| **LightGBM huber** (selected) | 10,000 | **$1.170** | $2.350 | **$0.657** | 0.942 | **89.7%** | **0.21%** | 2.82% | 7/7 |

Gain over the baseline: regression 40.0%, **huber 43.6%** (target >= 25%).

### 6.2 Learning curves (validation MAE while the trees were added)

| Trees | regression | huber |
|---:|---:|---:|
| 250 | $1.326 | $1.832 |
| 1,000 | $1.273 | $1.262 |
| 2,000 | $1.258 | $1.223 |
| 4,000 | $1.246 | $1.193 |
| 6,000 | (stopped at 4,382) | $1.182 |
| 8,000 | | $1.175 |
| 10,000 | | **$1.170** |

Huber starts slowly, because it limits how strongly big errors pull the trees. It passes
`regression` near 1,000 trees and keeps improving.

### 6.3 Checks

- **Verification**: every saved model was reloaded and scored again; the MAE matched the
  training run exactly, and the feature list matched the approved 14 features.
- **Same data**: all three models used exactly the same fit and validation trips.
- **Tests**: 181 pass, including 8 integration tests on the saved models
  (`tests/integration/test_model_outputs.py`).

---

## 7. Model selection

**Rule** (set before the run): the lowest validation MAE wins, because MAE is the primary
Stage 01 target.

**Selected: LightGBM huber.** Compared with `regression` it gives:

- 6% lower MAE ($1.17 vs $1.24) and a lower typical error ($0.66 vs $0.78);
- 2.6 times fewer big over-quotes (0.21% vs 0.54%) - the error customers notice most.

It is slightly worse on two measures: RMSE ($2.35 vs $2.33) and big under-quotes
(2.82% vs 2.39%). Both are well inside their targets.

The record of the choice is `models/selected_model.json` (model file, trees, validation
period, all metrics, feature list, LightGBM version 4.7.0, time of selection).

---

## 8. Decision - huber stopped at the tree cap (approved 2026-12-07)

Huber used all 10,000 trees: early stopping did not end it. At the end it was still
improving by about $0.0005 per 250 trees.

**Decision**: accept the model as it is. The remaining gain is below $0.01 per trip, and
another run would take more than an hour. Recorded in `config.yaml` as
`accepted_at_cap: ["huber"]`; the integration test fails for any model that reaches the cap
without this record.

---

## 9. Known limitations

1. **Tree cap** - see section 8.
2. **Batch scoring is slow.** The huber model is 235 MB (regression 101 MB). Scoring the
   2.7M validation trips took about 17 minutes. The 11.8M-trip test month will take about
   75 minutes in Stage 08. One fare quote for one customer is still a few milliseconds.
3. **Training times in the log are too high.** The logged "Train Time" includes scoring the
   validation week. For `regression` it also includes a pause of about 23 minutes between
   4,000 and 4,250 trees (normally 1 minute), most likely the computer sleeping.
   Pure tree-building times: regression about 20 minutes, huber 64 minutes.
4. **Progress lines are not in the log file.** The learning-curve values in section 6.2 were
   printed to the console by the training process; the log file holds the final values.
5. **Validation is one week** (late February). It has no public holidays and no March
   weather. Stage 08 checks a whole new month.
6. **Vendor 1 bias** (decision D-6) and the drift check (D-5) are unchanged: they are
   handled in Stages 08-10.

---

## 10. What goes to Stage 08

- The selected model `models/lightgbm_huber.txt` and its record `models/selected_model.json`.
- The baseline `models/baseline_linear.json`, scored on the test month as the reference.
- The same metrics code and the same Stage 01 targets.
- Rule for Stage 08: the test month is scored **once**. The model is not changed after that.
