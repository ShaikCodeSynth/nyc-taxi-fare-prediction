# Model Card - NYC Taxi Upfront Fare Model

Format after Mitchell et al., *Model Cards for Model Reporting* (2019).
Every number below comes from a committed table in `reports/tables/` or `models/`.

| | |
|---|---|
| **Model** | `lightgbm_huber` - gradient-boosted trees (LightGBM 4.7.0), Huber loss |
| **Version** | 1.0 (release v1.1.0 asset `lightgbm_huber.txt.xz`, SHA-256 `0900b1fb…15a3`) |
| **Owner** | Shaik Basha |
| **Trained** | 2026-12-07 on NYC TLC yellow-taxi trips, 1 Jan - 22 Feb 2016 |
| **Status** | Portfolio model. Not for real pricing until retrained on current fares (see *Caveats*) |
| **Record** | [`models/selected_model.json`](../models/selected_model.json), [`models/test_evaluation.json`](../models/test_evaluation.json) |

---

## 1. Intended use

**Primary use:** show a customer an **upfront estimate of the metered fare** (`fare_amount`)
at booking time, together with a price range, for a yellow-taxi trip inside New York City.

**Primary users:** a booking app (through the `POST /quote` API) and, indirectly, its riders.

**Out of scope - do not use the model to:**

| Use | Why not |
|---|---|
| Quote tolls, tips, surcharges or the total amount | Not in the target; tolls depend on the route, tips on the rider |
| Set dynamic / surge prices | The model learned the regulated meter; it has no demand signal |
| Quote trips over 20 straight-line miles | Under-quoted by $15.57 on average (557 test trips) - the service refuses them |
| Quote trips starting or ending outside the NYC training area | No training data there - the service refuses them |
| Price trips in years other than 2015-2016 without retraining | Fares changed; the model does not know it |
| Judge drivers, routes or vendors | The model predicts a price, not behaviour |

## 2. Model details

| | |
|---|---|
| Algorithm | LightGBM gradient boosting, objective `huber` (alpha = 0.9) |
| Size | 10,000 trees, up to 255 leaves each; 235 MB text file (64.9 MB compressed) |
| Key settings | learning rate 0.1, min 100 trips per leaf, 90% features and 80% rows per tree, seed 42 |
| Selection | Lowest validation MAE among a linear baseline, LightGBM squared error and LightGBM Huber |
| Inputs (14) | pickup / dropoff latitude and longitude, straight-line miles, hour, day of week, weekend flag, 6 airport flags (JFK, LGA, EWR x pickup, dropoff) |
| Not used | Meter distance, duration, passengers, payment, vendor - unknown at booking or no effect |
| Output | Fare in USD; the service adds a price range from validation-week errors (10th-90th percentile) |
| Serving cost | 340 MB memory per process once loaded (560 MB peak while loading), 8.6 s to load; 22.6 ms median / 28.5 ms p95 per quote over HTTP |

Why these choices: [Architecture Decision Records](adr/README.md).

## 3. Data

| Split | Period | Trips | Used for |
|---|---|--:|---|
| Fit | 1 Jan - 22 Feb 2016 | 18,898,552 | training |
| Validation | 23 - 29 Feb 2016 | 2,718,672 | early stopping, model choice, price ranges |
| Test | March 2016 | 11,845,326 | scored **once**, behind a guard file |
| Drift | January 2015 | 12,332,504 | stability over time (1M-trip sample scored) |

Source: [NYC TLC trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
(public; no personal data). Before training, 9 data quality rules removed 3.08% of rows
(GPS at 0,0, meter overflows, impossible durations, voided trips…); every removed row is
kept in quarantine with the rule it broke.

## 4. Metrics

Fixed in Stage 01, before any model was trained. "Within ±$2.50" is the headline because
that is what a rider notices.

| Metric | Target | Validation | **Test (March 2016)** | Baseline (test) |
|---|---|--:|--:|--:|
| Mean absolute error (MAE) | ≤ $2.00 | $1.17 | **$1.19** | $2.10 |
| Quotes within ±$2.50 | ≥ 80% | 89.7% | **89.5%** | 74.8% |
| Over-quoted by more than $5 | ≤ 5% | 0.21% | **0.21%** | 1.73% |
| Under-quoted by more than $5 | ≤ 5% | 2.82% | **2.83%** | 5.87% |
| R² | ≥ 0.85 | 0.942 | **0.943** | 0.886 |
| MAE gain over baseline | ≥ 25% | 43.6% | **43.4%** | - |
| MAE change on January 2015 | ≤ +20% | - | **+0.4%** | - |

Error distribution on the test month (quote minus meter fare): median $0.01, middle 50% from
-$0.82 to +$0.59, middle 90% from -$3.63 to +$1.68. The model **under-quotes more often than it
over-quotes**: traffic adds time that a booking-time model cannot see.

## 5. Performance by group (test month)

Groups were fixed in the evaluation plan before scoring. All 11,845,326 trips.

| Group | Share of trips | MAE | Within ±$2.50 | Mean error | Service action |
|---|--:|--:|--:|--:|---|
| No airport | 93.3% | $1.13 | 90.4% | -$0.36 | normal range |
| JFK | 2.8% | $1.25 | 87.6% | -$0.45 | normal range |
| LaGuardia | 3.7% | $2.44 | 69.2% | -$0.99 | **wider range + message** |
| Newark | 0.15% | $3.98 | 51.6% | -$1.93 | **wider range + message** |
| 0-1 mile | 36.6% | $0.92 | 94.0% | -$0.32 | |
| 5-10 miles | 6.5% | $2.42 | 69.2% | -$0.88 | |
| 10-20 miles | 2.7% | $1.19 | 86.8% | -$0.37 | |
| Over 20 miles | 0.005% | $17.38 | 16.2% | -$15.57 | **no quote** |
| Weekday | 73.6% | $1.22 | 88.9% | -$0.41 | |
| Weekend | 26.4% | $1.10 | 91.2% | -$0.33 | |
| Vendor 1 / Vendor 2 | 46% / 54% | $1.17 / $1.21 | 89.8% / 89.3% | -$0.36 / -$0.41 | |

The hour of day ranges from 94.5% within ±$2.50 (06:00) to 86.6% (10:00-11:00): busy daytime
traffic is the hardest to predict.

## 6. Explanations

SHAP on the test month: straight-line distance moves a quote by **$5.66** on average, the hour by
$0.58, the pickup and dropoff coordinates by $0.30-$0.42 each, the weekday by $0.27, airport flags
by under $0.04. The top 11 features rank the same on two random halves of the data, so the ranking is stable.

## 7. Ethical and fairness considerations

- **No personal data.** Inputs are coordinates and a timestamp; nothing identifies a rider or driver.
- **Location is an input.** A quote can differ by neighbourhood for the same distance - that is
  how the meter works (traffic, airports). It is **not yet measured** whether errors are larger in
  some boroughs than others; a per-borough error table is a required check before real use
  (see the [rollout plan](rollout_plan.md)).
- **Direction of errors.** Under-quotes (2.83% by more than $5) surprise riders at the end of the
  ride; over-quotes (0.21%) may lose the booking. The price range and the airport messages exist
  so that the rider is told when a quote is less certain.
- **Refusing is a feature.** The service gives no quote rather than a bad one: over 20 miles,
  same pickup and dropoff, or outside New York.

## 8. Caveats and recommendations

1. **The fares are from 2015-2016.** NYC fares have risen since. Retrain on recent months and
   rebuild the price ranges before any real use; the monthly monitoring would raise an alert at once.
2. **Straight-line distance, no live traffic.** Adding the driving-route distance and expected
   travel time from a routing service is the largest expected improvement.
3. **Airports.** Newark and LaGuardia are the weak spots; route-specific features are the next step.
4. **Price-range coverage** was 73-76% on January 2015 against about 80% on March 2016 - the
   check closest to its limit, and the first thing to watch.
5. **Monitoring:** 16 checks every month (input drift, accuracy, range coverage, no-quote share).
   Any alert means retrain; warnings two months in a row mean investigate.

Full detail: [evaluation_report.md](evaluation_report.md) · [final_report.md](final_report.md)
