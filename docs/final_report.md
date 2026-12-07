# NYC Taxi Upfront Fare Prediction - Final Report

**Date:** 2026-12-07
**Scope:** an end-to-end data science project, from raw data to a monitored quote service
**Data:** NYC TLC yellow-taxi trip records, January 2015 and January-March 2016 (47.2 million trips)

---

## Summary

A passenger wants to know the price **before** the ride. This project builds a model that quotes
the meter fare from booking information only (pickup and dropoff location, and time), serves it
through an API and a demo app, and monitors it.

On a month it had never seen (March 2016, 11.8 million trips) the model:

- quotes **89.5%** of trips within ±$2.50 of the meter fare (target ≥ 80%);
- has a mean absolute error of **$1.19** (target ≤ $2.00), **43% lower** than a simple
  distance-based baseline (target ≥ 25%);
- meets **all 7** business and model targets set before any modelling started;
- is as accurate on a month from a year earlier (January 2015: MAE +0.4%), so it is stable over time;
- answers one quote in **28.5 ms** (p95, over HTTP; target < 100 ms).

Where it is weaker - Newark and LaGuardia trips, and trips over 20 miles - the service says so:
wider price ranges with a message, or no automatic quote.

---

## 1. Problem and targets (Stage 01)

A quote that is too high loses customers; too low loses revenue. Targets were fixed first and
never changed afterwards:

| Target | Value |
|--------|-------|
| Quotes within ±$2.50 of the meter fare | ≥ 80% |
| Mean absolute error (MAE) | ≤ $2.00 |
| Improvement over a simple baseline | ≥ 25% |
| Quotes more than $5 too high / too low | ≤ 5% each |
| Accuracy loss on another period (drift) | ≤ 20% |
| Time per quote | < 100 ms |

The target is `fare_amount` (the metered fare; tolls and tips are not part of the quote).
→ [docs/business/](business/)

## 2. Data and cleaning (Stages 02-04)

- 4 CSV files (6.89 GB) converted to Parquet (0.88 GB) with DuckDB; every row counted.
- Nine data quality rules were first **measured**, then approved, then **applied** with the same code:
  GPS points outside New York (including 772,525 pickups at 0, 0), impossible fares (up to
  $429,496.72 from a meter overflow), durations, distances, voided trips, unknown rate codes.
- **3.08% of rows removed**, none lost: every removed row is kept in a quarantine folder with
  the rule it broke. 45.8 million clean trips remain.

→ [data_understanding_report.md](data_understanding_report.md)

## 3. What drives a fare (Stage 05)

Six questions were written down before exploring, each tied to a decision. Only the training
months were explored.

- Distance explains most of it (correlation 0.97).
- Time matters: a mile costs **65% more at 9:00 than at 4:00** (traffic).
- Airports have their own rules: JFK-Manhattan is a **$52 flat fare**; Newark trips are long and varied.
- The number of passengers has no effect, so it was dropped.

→ [eda_report.md](eda_report.md)

## 4. Features and split (Stage 06)

**14 features**, all known at booking time: pickup and dropoff coordinates, straight-line
distance, hour, day of week, weekend, and 6 airport flags. The meter distance would be a
stronger feature (0.966 vs 0.940 correlation) but is only known after the ride, so it is
**not** used; tests prove it never reaches the model.

| Split | Months | Trips | Use |
|-------|--------|------:|-----|
| Fit | Jan 1 - Feb 22, 2016 | 18,898,552 | training |
| Validation | Feb 23-29, 2016 | 2,718,672 | early stopping, model choice, price ranges |
| Test | March 2016 | 11,845,326 | scored **once** at the end |
| Drift | January 2015 | 12,332,504 | stability over time |

A split **by time**, not at random, reflects real use: the model always predicts the future.

## 5. Model (Stage 07)

| Model | Validation MAE | Within ±$2.50 | Targets met |
|-------|---------------:|--------------:|------------:|
| Baseline: $4.13 + $3.92 per straight-line mile | $2.07 | 75.3% | 3/7 |
| LightGBM, squared error | $1.24 | 89.3% | 7/7 |
| **LightGBM, Huber loss (selected)** | **$1.17** | **89.7%** | **7/7** |

The Huber loss is less pulled by the few extreme fares, which gives the lowest MAE and the
fewest large over-quotes (0.21%).
→ [modeling_report.md](modeling_report.md)

## 6. Results on unseen data (Stage 08)

The test month was opened **once**; a guard file blocks a second scoring, so the model could not
be tuned on it.

| Metric | Validation | **Test (March 2016)** | Baseline (test) | Target |
|--------|-----------:|----------------------:|----------------:|--------|
| MAE | $1.17 | **$1.19** | $2.10 | ≤ $2.00 ✓ |
| Within ±$2.50 | 89.7% | **89.5%** | 74.8% | ≥ 80% ✓ |
| Over-quote > $5 | 0.21% | **0.21%** | 1.73% | ≤ 5% ✓ |
| Under-quote > $5 | 2.82% | **2.83%** | 5.87% | ≤ 5% ✓ |
| R² | - | **0.943** | - | ≥ 0.85 ✓ |
| Gain over baseline | 43.6% | **43.4%** | - | ≥ 25% ✓ |

- Validation and test agree closely: the model was not over-tuned.
- **Drift:** January 2015 MAE only +0.4% above March 2016 (limit +20%).
- **Why a quote is what it is (SHAP):** distance moves a quote by $5.66 on average, the hour by
  $0.58, the location by $0.30-$0.42.
- **Weak spots:** Newark (51.6% within ±$2.50), LaGuardia (69.2%) and the 557 trips over 20 miles
  (under-quoted by about $16). Under-quotes are more common than over-quotes: traffic adds time
  the model cannot see.

Decision: **go with limits.**
→ [evaluation_report.md](evaluation_report.md)

## 7. Deployment (Stage 09)

- **Quote service** with the Stage 08 limits: refused outside New York; no quote for the same
  place or over 20 miles; LaGuardia and Newark get a wider range and a message.
- **Price range** with every quote, from validation-week errors (about 80% of fares fall inside):
  normal -$1.10 / +$2.17, LaGuardia -$2.18 / +$5.24, Newark -$3.93 / +$7.50.
- **No training/serving skew:** the service builds features with the training SQL; 1,000 test
  trips re-quoted from booking inputs equal the Stage 08 predictions (within 1e-6).
- **FastAPI** service (`POST /quote`, `/health`, `/model-info`) and a **Streamlit** demo app with a map.
- **Speed:** p50 22.6 ms, p95 28.5 ms, max 70.7 ms over HTTP (500 quotes).

Example: Times Square → JFK, weekday 17:30 → **$51.92** (flat fare $52).
→ [deployment_report.md](deployment_report.md)

## 8. Monitoring (Stage 10)

A monthly check compares a new month with the reference month (March 2016, all trips):

| Check | Needs meter fares | Warning / alert |
|-------|:-----------------:|-----------------|
| Input drift (PSI): distance, hour, weekday, trip group | no | > 0.10 / > 0.25 |
| MAE change; Stage 01 rates | yes | alert: +20%, < 80%, > 5% |
| Accuracy per trip group | yes | warning: 5 points below reference |
| Fares inside the price range | yes | warning: below 70% |
| Share of no-quote trips | no | warning: doubles |

**Rule:** any alert → retrain; warnings in two months in a row → investigate.

Example run on January 2015: **16 of 16 checks OK, no action.** The closest check to its limit is
the price range (73-76% of fares inside, against about 80% in March 2016): the first thing to watch.

A lesson from building it: the first version compared against a *sample* of the reference month,
and sampling noise in the small Newark group (about 1,500 trips) raised a false warning. The
reference now uses all trips.

## 9. Limits

- **Old fares.** The model learned 2015-2016 fares; New York fares have risen since. It must be
  retrained on recent data before any real use - the monitoring would flag this at once.
- **Straight-line distance**, not the driving route; no live traffic or road closures.
- **Tolls and tips** are not quoted.
- **Local demo:** the API has no login, rate limit or HTTPS.

## 10. Next steps

1. Retrain on recent trip records and rebuild the price ranges.
2. Add the driving-route distance and expected travel time from a routing service.
3. Improve airport trips (Newark, LaGuardia) with route-specific features.
4. Run the monitoring every month on new trips; automate retraining when the rule says so.
5. Harden the API (authentication, rate limiting, HTTPS, several workers).

## How the project was run

- **CRISP-DM**, one stage at a time, each ending in a report and a step-by-step PDF guide
  ([docs/guides/](guides/)).
- **Plans fixed before results**: targets, questions, features, model plan, evaluation and
  monitoring were written into `configs/config.yaml` before the numbers were seen; every later
  change is recorded there with its reason.
- **Tested:** 290 automated tests, including leakage guards, the score-once guard, the
  training/serving parity test and checks that every report table agrees with its source.
- **Tools:** Python, DuckDB, LightGBM, FastAPI, Streamlit, pytest.
