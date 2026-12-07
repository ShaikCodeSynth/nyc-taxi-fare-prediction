# KPIs and Success Metrics

## 1. Business KPIs (what the business cares about)

| KPI                     | Definition                                         | Target  |
|-------------------------|----------------------------------------------------|---------|
| Estimate accuracy rate  | % of trips where the estimate is within ±$2.50     | ≥ 80%   |
|                         | of the real fare                                   |         |
| Large over-estimate rate| % of trips where the estimate is more than $5      | ≤ 5%    |
|                         | ABOVE the real fare (customer may cancel)          |         |
| Large under-estimate rate| % of trips where the estimate is more than $5     | ≤ 5%    |
|                         | BELOW the real fare (customer complaint)           |         |

## 2. Model Metrics (what the data scientist optimizes)

| Metric      | Meaning                                        | Target                      |
|-------------|------------------------------------------------|-----------------------------|
| MAE         | Average size of the error in dollars           | ≤ $2.00 (primary metric)    |
| RMSE        | Like MAE, but punishes big errors more         | ≤ $3.50                     |
| Median AE   | Error of the "typical" trip                    | ≤ $1.25                     |
| R²          | Share of fare variation the model explains     | ≥ 0.85                      |
| vs baseline | MAE improvement over the baseline model        | ≥ 25% lower MAE             |

### Simple examples
- Real fares $10, $20, $30; predictions $11, $18, $30
  - errors: $1, $2, $0 → **MAE** = (1 + 2 + 0) / 3 = **$1.00**
  - **RMSE** = √((1² + 2² + 0²) / 3) = **$1.29** (higher, because the $2 error counts more)

## 3. Baseline Model
A model is only useful if it beats a simple rule. Baseline:
**linear regression on the straight-line distance between pickup and dropoff.**
Any final model must reduce MAE by at least 25% compared with this baseline.

## 4. Operational Metrics (for deployment)

| Metric             | Definition                                       | Target           |
|--------------------|--------------------------------------------------|------------------|
| Prediction latency | Time for the API to return one estimate          | < 100 ms         |
| Model stability    | MAE on Jan 2015 (drift check) vs March 2016 test | within +20%      |

## 5. Evaluation Rules
- All metrics are measured on the **test set (March 2016)**, never on
  training data.
- Business KPIs are reported **overall and by segment** (short trips,
  long trips, airport trips, time of day), so weak spots are visible.
- Targets are initial and may be **reviewed after EDA (Stage 05)**. Any
  change is documented with the reason, never silently adjusted after
  seeing model results.
