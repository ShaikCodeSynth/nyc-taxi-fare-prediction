# ADR-0007: One feature recipe for training and serving, proved by a parity test

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 06, proved in Stage 09)

## Context
Training/serving skew is one of the most common ways a model fails quietly in production: the
batch pipeline computes a feature one way (SQL over millions of rows) and the API computes it
another way (Python for one request). A small difference - a time zone, a rounding, a different
airport box - changes every quote and no error is raised.

## Options
1. Re-write the features in Python for the API - fast to write, two implementations to keep in sync.
2. A feature store - the industry answer at scale, but a large new system for 14 features.
3. **One function that builds the features as DuckDB SQL**, called by the training pipeline on
   Parquet files and by the quote service on a one-row table.

## Decision
Option 3: `feature_select_list` in `src/nyc_taxi_fare/features/build_features.py`. The quote
service builds its one-row input and runs the same SQL. A parity test re-quotes 1,000 test-month trips from their booking
inputs through the service and requires the result to equal the Stage 08 batch predictions
within 1e-6.

## Consequences
- Skew is ruled out by a test, not by care: a change to either path that breaks parity fails the
  test suite. The parity test needs the test-month data, so it runs on the data machine; GitHub
  CI (no data) skips it and runs the unit tests of the feature SQL instead.
- One SQL query per quote costs a few milliseconds; the end-to-end p95 is still 28.5 ms.
- If the system grows to many models sharing features, a feature store becomes worth its cost;
  this recipe would be its first entry.
