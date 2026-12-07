# Assumptions and Risks

## 1. Assumptions

| ID   | Assumption                                                         | If it is wrong                         |
|------|--------------------------------------------------------------------|----------------------------------------|
| A-01 | The meter fare (`fare_amount`) is recorded correctly for most trips| Model learns wrong prices; cleaning must remove bad rows |
| A-02 | Fare rules (rates per mile/minute) did not change between Jan 2015 and Mar 2016 | Drift check on Jan 2015 will show it |
| A-03 | Pickup/dropoff coordinates are accurate enough (GPS error < ~100 m)| Distance estimates are noisy           |
| A-04 | The booking app knows pickup and dropoff coordinates at booking time | Model cannot be used in production    |
| A-05 | Straight-line distance is a good proxy for the driven distance     | Accuracy target may not be reached     |
| A-06 | Customers accept an estimate within ±$2.50 as "accurate"           | KPI target must be redefined with Product |
| A-07 | A sample of the data is enough to train a good model (full 47.2M rows not needed) | Training on more data in Stage 07 |

## 2. Risk Register

Likelihood and Impact: Low / Medium / High

| ID   | Risk                                              | Likelihood | Impact | Mitigation                                       | Stage |
|------|---------------------------------------------------|------------|--------|--------------------------------------------------|-------|
| R-01 | **Data leakage**: an after-ride column is used as a feature | Medium | High | Usage classes in data_requirements.md; automated test that checks model features | 06, 07 |
| R-02 | Data too large for laptop memory (6.9 GB CSV)     | High       | Medium | DuckDB + Parquet, process in chunks, sample for modeling | 02 |
| R-03 | Bad data (zero coordinates, negative fares, impossible trips) | High | High | Data quality rules DQ-01 to DQ-08, quarantine | 04 |
| R-04 | Schema differences between files (`RateCodeID` vs `RatecodeID`) | Certain | Medium | Standardise column names during ingestion | 02 |
| R-05 | Traffic makes fares unpredictable (same trip, very different fare) | High | Medium | Time-of-day and day-of-week features; report error by segment | 06, 08 |
| R-06 | Airport flat fares (JFK) behave differently from metered fares | Medium | Medium | Airport features from coordinates; separate evaluation segment | 06, 08 |
| R-07 | Model works on 2016 data but not on other periods (drift) | Medium | High | Drift check on Jan 2015; monitoring plan | 08, 10 |
| R-08 | Future TLC data has no coordinates (zone IDs from July 2016) | Certain | Medium | Documented in data_requirements.md; production uses app coordinates | 09, 10 |
| R-09 | Model too slow for real-time use                  | Low        | Medium | Latency target < 100 ms, measured in Stage 09   | 07, 09 |
| R-10 | Rare events (snowstorms, holidays) distort the data | Medium   | Low    | Identify in EDA; flag or exclude unusual days    | 05    |

## 3. Constraints

| Constraint        | Detail                                                       |
|-------------------|--------------------------------------------------------------|
| Hardware          | One Windows laptop; no cloud, no GPU                         |
| Software          | Python 3.11, conda `defaults` channel only                   |
| Data              | Only the 4 provided files; no weather or event data          |
| Time              | Portfolio project, built stage by stage                      |
| Privacy           | No personal data used or created                             |

## 4. Review
This document is reviewed at the end of Stages 03, 05 and 08. New risks
are added with the next free ID; closed risks are marked, never deleted.
