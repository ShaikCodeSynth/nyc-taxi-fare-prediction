# Data Understanding Report (Stage 03)

| Item | Value |
|---|---|
| Project | NYC Taxi Fare Prediction (upfront fare at booking time) |
| Stage | 03 - Data Understanding (CRISP-DM phase 2) |
| Data | 4 monthly files, **47,248,845 trips**, 19 columns + `source_file` |
| Source | `data/interim/*.parquet` (Stage 02 output, read-only here) |
| Script | `scripts/run_stage_03_data_understanding.py` |
| Log | `logs/stage_03_data_understanding.log` |
| Evidence | 5 tables in `reports/tables/` (listed in section 10) |
| Status | Findings measured. **No row has been changed or removed.** |

---

## 1. Summary

- All 47,248,845 rows were profiled. The view row count matches Stage 02 exactly.
- The data is **usable**. **1,411,726 rows (2.988%)** break at least one quality rule, which leaves about **45.8 million** clean trips for modelling.
- The biggest problem is **GPS**: **870,884 trips (1.843%)** have coordinates outside the NYC area. Most of them are exactly (0, 0).
- The target `fare_amount` has errors at both ends:
  - negative fares down to **−$957.60**;
  - one meter overflow of **$429,496.72**.
- The middle 98% of fares (**$3.50 to $52.00**) is clean.
- Every pickup lies inside its file's month. The time-based train / test / drift split is therefore clean.
- One code is not in the data dictionary: `RatecodeID = 99` (1,342 rows).
- There are 386 exact duplicate rows. 383 of them are in the 2015-01 file.

---

## 2. Target column - `fare_amount`

| Statistic | Value |
|---|---|
| Missing | 0 |
| Negative | 17,153 |
| Zero | 13,891 |
| Minimum | −$957.60 |
| p0.1 / p1 / p5 | $2.50 / $3.50 / $4.50 |
| p25 / **median** / p75 | $6.50 / **$9.00** / $14.00 |
| p95 / p99 / p99.9 | $33.00 / $52.00 / $80.00 |
| Maximum | $429,496.72 |
| Mean / std | $12.39 / $78.62 (the std is inflated by the outliers) |

**Findings**

1. **The negative fares are refunds or corrections, not real trips.** A passenger cannot be quoted a negative upfront price.
2. **$429,496.72 is a meter overflow.** The number is close to 2³² / 10,000, which points to a software or counter error.
3. **$2.50 at p0.1 is the NYC flag-drop fare** (the minimum metered fare in 2015–2016). This supports the lower bound of DQ-02.
4. **$52.00 at p99 is the JFK airport flat fare** (RatecodeID 2, 1.95% of trips). This is a real business pattern, not an outlier. The model must learn it from the pickup and dropoff locations.
5. The distribution is **strongly right-skewed** (median $9, mean $12.39). This affects the choice of loss function and metric in Stage 07.

**Decision:** keep DQ-02 (fare from $2.50 to $250.00). It removes 40,898 rows (0.087%). The upper bound of $250 is about 3× the p99.9 value, so real long trips are kept.

---

## 3. Feature columns

The 6 booking-time features are pickup datetime, passenger count, and the pickup and dropoff coordinates.

### 3.1 Coordinates

| Column | Zeros | Min | p1 | p50 | p99 | Max |
|---|---|---|---|---|---|---|
| pickup_longitude | 772,525 | −161.70 | −74.01 | −73.98 | **0.00** | 94.64 |
| pickup_latitude | 772,525 | −77.04 | **0.00** | 40.75 | 40.81 | 404.70 |
| dropoff_longitude | 733,832 | −740.17 | −74.01 | −73.98 | **0.00** | 85.27 |
| dropoff_latitude | 733,833 | −77.04 | **0.00** | 40.75 | 40.83 | 459.53 |

**Findings**

1. **772,525 pickups (1.635%) are exactly (0, 0).** This is the "no GPS fix" value. It is why p1 or p99 of the coordinates is 0.00.
2. Some values are physically impossible, such as latitude 404.7 or longitude −740.17. These look like shifted decimal points.
3. The real coordinates are tightly packed around Manhattan: the median is (40.75, −73.98).
4. The GPS error rate is **higher in 2015-01 (2.125%)** than in 2016 (1.69–1.77%). This is an early sign of drift between the two years (see section 7).

**Decision:** keep DQ-01, the NYC box. Latitude must be between 40.5 and 41.0 and longitude between −74.3 and −73.7, for both pickup and dropoff. It removes 870,884 rows (1.843%). There is no way to repair a missing coordinate, and a fare quote without a location is meaningless.

### 3.2 `passenger_count`

| Value | Share |
|---|---|
| 1 | 70.98% |
| 2 | 14.22% |
| 5 | 5.40% |
| 3 | 4.05% |
| 6 | 3.40% |
| 4 | 1.93% |
| **0** | **0.02%** (8,214 rows) |
| 7, 8, 9 | 0.00% (under 100 rows in total) |

**Decision:** keep DQ-03 (1 to 6 passengers). It removes 8,441 rows (0.018%). A count of 0 is a driver input error, and more than 6 passengers is not allowed in a yellow cab. The rate is 10× higher in 2015-01 (0.052%) than in 2016 (0.005%).

### 3.3 `tpep_pickup_datetime`

- The range is 2015-01-01 00:00:00 to 2016-03-31 23:59:59. **0 values are missing.**
- **0 pickups fall outside their file's month.** DQ-07 = 0.

**Decision:** keep DQ-07 as a safety check. It costs nothing today and protects the time-based split if new files are added.

---

## 4. Cleaning-only columns (used to filter, never as features)

### 4.1 `tpep_dropoff_datetime` → trip duration (DQ-04)

- 16,606 dropoffs (0.035%) fall outside the pickup file's month. Some are months later, up to 2016-06-29. Others are **before the pickup**: a 2015-02 dropoff appears in the 2016-02 file.
- **Decision:** keep DQ-04 (duration from 1 to 180 minutes). It removes 443,535 rows (0.939%). This one rule catches the reversed times, the "forgot to end the trip" cases and the 0-minute trips.

### 4.2 `trip_distance` (DQ-05)

| Statistic | Value |
|---|---|
| Zeros | 282,240 |
| Negatives | 1 |
| Min / Max | −3,390,583.8 / 19,072,628.8 miles |
| p50 / p99 / p99.9 | 1.69 / 18.49 / 24.06 miles |

**Decision:** keep DQ-05 (distance above 0 and up to 100 miles). It removes 282,698 rows (0.598%). Zero distance with a positive fare usually means a cancelled trip or a meter error.

### 4.3 `payment_type` (DQ-06)

| Code | Meaning | Share |
|---|---|---|
| 1 | Credit card | 65.34% |
| 2 | Cash | 34.20% |
| 3 | No charge | 0.35% |
| 4 | Dispute | 0.12% |
| 5 | Unknown | 0.00% |
| 6 | Voided trip | not present |

**Decision:** keep DQ-06 (exclude codes 3, 4 and 6). It removes 220,142 rows (0.466%). The fare of a no-charge or disputed trip is not the price the customer actually paid.

### 4.4 `RatecodeID`

| Code | Meaning | Share |
|---|---|---|
| 1 | Standard metered | 97.55% |
| 2 | JFK flat fare | 1.95% |
| 5 | Negotiated | 0.30% |
| 3 | Newark | 0.16% |
| 4 | Nassau / Westchester | 0.04% |
| 6 | Group ride | 0.00% |
| **99** | **not in dictionary** | 0.003% (1,342 rows) - finding **DICT-001** |

**Open question (see section 8):** no rule covers `RatecodeID` today. Code 99 and code 5 (negotiated: the price is agreed by hand, not by the meter) are candidates for an extra rule.

### 4.5 `VendorID`, `store_and_fwd_flag`

- `VendorID` is 2 for 52.96% of trips and 1 for 47.04%.
- `store_and_fwd_flag` is N for 99.34% and Y for 0.66%.
- Both columns use only known codes. **No action needed.**

---

## 5. Forbidden columns (leakage - never used as features)

The columns `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge` and `total_amount` are known only **after** the trip.

- They also contain errors. For example, the largest `tip_amount` is $3,950,588.80, and 17,157 rows have a negative `total_amount`.
- `improvement_surcharge` has 3 missing values. It is the only column with any missing values.

**Decision:** no cleaning rule depends on these columns. They are dropped before modelling, so their errors do not matter for the model.

---

## 6. Data quality rules - measured results

The table shows the share of rows that break each rule, in percent. One row can break several rules. ANY counts each such row once.

| Rule | Name | All rows | % | 2015-01 | 2016-01 | 2016-02 | 2016-03 | Decision |
|---|---|---|---|---|---|---|---|---|
| DQ-01 | coordinates_outside_nyc | 870,884 | 1.843 | 2.125 | 1.772 | 1.757 | 1.692 | Approve |
| DQ-02 | fare_out_of_range | 40,898 | 0.087 | 0.080 | 0.088 | 0.089 | 0.091 | Approve |
| DQ-03 | passenger_count_out_of_range | 8,441 | 0.018 | 0.052 | 0.005 | 0.005 | 0.006 | Approve |
| DQ-04 | duration_out_of_range | 443,535 | 0.939 | 0.893 | 0.958 | 0.945 | 0.963 | Approve |
| DQ-05 | distance_out_of_range | 282,698 | 0.598 | 0.624 | 0.588 | 0.596 | 0.583 | Approve |
| DQ-06 | excluded_payment_type | 220,142 | 0.466 | 0.397 | 0.474 | 0.480 | 0.517 | Approve |
| DQ-07 | pickup_outside_file_month | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | Approve (safety) |
| **ANY** | any rule DQ-01..07 | **1,411,726** | **2.988** | 3.177 | 2.928 | 2.925 | 2.903 | - |
| DQ-08 | exact_duplicate_rows | 386 | 0.001 | 383 rows | 1 | 1 | 1 | Approve |

**Checks on these numbers**

- The ANY count (1,411,726) is above the largest single rule (870,884) and below the sum of all the rules (1,866,598). Many bad rows break several rules at once. The integration tests check this automatically.
- The rates are **stable across the 2016 months** (2.90–2.93%). The training data (Jan and Feb) and the test data (Mar) are therefore of equal quality.

> **Update (Stage 04):** after DQ-09 was approved (section 8), the Stage 03 tables were
> regenerated and now also contain DQ-09 = 141,719 rows. ANY over DQ-01..07 + DQ-09 is
> **1,453,791 (3.077%)**. The numbers above are the original DQ-01..07 measurement.

**Recommendation:** in Stage 04, change `data_quality.status` from `proposed` to `approved` and apply DQ-01 to DQ-08 with the thresholds unchanged. Expected result: about **45,836,700 clean rows (97.0%)**. Stage 04 computes the exact number.

---

## 7. Drift signal: 2015-01 vs 2016

The 2015-01 file is the held-out drift check. It already differs from 2016:

| Signal | 2015-01 | 2016 (avg) |
|---|---|---|
| Rows breaking any rule | 3.18% | 2.92% |
| GPS outside NYC | 2.13% | 1.74% |
| passenger_count out of range | 0.052% | 0.005% |
| Exact duplicates | 383 | 1 per file |

This is a **data-quality** difference. In Stage 05 (EDA) we check whether the fares themselves also changed between the two years. The 2015 fare rules are the same as in 2016, so we expect them to be similar.

---

## 8. Open questions for Stage 04 (need your decision)

| # | Question | Rows | Recommendation |
|---|---|---|---|
| Q-1 | Drop `RatecodeID = 99`, which is not in the dictionary? | 1,342 (0.003%) | **Drop**: the code meaning is unknown. This would need a new rule, DQ-09. |
| Q-2 | Drop `RatecodeID = 5` (negotiated fare)? | 140,377 (0.297%) | **Drop**: a hand-negotiated price cannot be predicted from the trip. This would be part of DQ-09. |
| Q-3 | Keep JFK flat-fare trips (`RatecodeID = 2`)? | 922,318 (1.952%) | **Keep**: these are real, common trips. The model learns them from the location. |
| Q-4 | Use the 1-to-180-minute duration rule as it is? | 443,535 | Keep it. Revisit only if EDA shows many real trips over 3 hours. |

Q-1 and Q-2 would add a new rule. I will not add it unless you approve.

**Decision (2026-12-07):** Q-1 and Q-2 approved. New rule **DQ-09** `ratecode_not_predictable` uses an allow-list (`allowed_ratecodes: [1, 2, 3, 4, 6]`), so codes 5 and 99 are removed. Expected rows from the Stage 03 value counts: 140,377 + 1,342 = **141,719 (0.300%)**. Some of these rows also break other rules, so the exact new ANY total is measured in Stage 04. Q-3 (keep JFK) and Q-4 (keep 1–180 min) were accepted as recommended. `data_quality.status` is now `approved`.

---

## 9. Risks

| ID | Risk | Mitigation |
|---|---|---|
| R-1 | Dropping GPS-zero trips might remove some areas more than others, which would bias the model. | In Stage 05, compare the pickup time and vendor mix of the dropped and kept rows. |
| R-2 | The fare rules of 2015–2016 are not today's rules, so the model would quote old prices. | Already covered by assumption A-02 and risk R-07 in `docs/business/assumptions_and_risks.md`. The model is a demonstration on historical prices. |
| R-3 | The fare is right-skewed, so a squared-error model is pulled up by expensive trips. | Compare RMSE with MAE and use a log-target option in Stage 07. |
| R-4 | 2015-01 has more data errors than 2016. | If drift is detected, check it after cleaning, not on the raw data. |

---

## 10. Evidence (result tables)

| File | Content |
|---|---|
| `reports/tables/stage_03_column_profile.csv` | 12 numeric columns × 5 scopes: missing, zeros, negatives, min/mean/std/max, 9 percentiles |
| `reports/tables/stage_03_value_counts.csv` | 5 categorical columns: count and % per value, per file and ALL |
| `reports/tables/stage_03_datetime_profile.csv` | 2 datetime columns: range, missing, outside-file-month |
| `reports/tables/stage_03_quality_rule_violations.csv` | DQ-01..07 + ANY, per file and ALL |
| `reports/tables/stage_03_duplicates.csv` | DQ-08 exact duplicates, per file and ALL |

All numbers in this report come from these tables and from the Stage 03 log. 73 automated tests pass, including 4 that check these tables against the Stage 02 row counts.
