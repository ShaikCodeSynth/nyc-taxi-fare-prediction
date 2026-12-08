# ADR-0001: Split the data by time, and score the test month once

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 01, confirmed in Stage 06)

## Context
The model will always quote trips that happen **after** the data it was trained on. A random
split lets trips from the same days, streets and traffic jams appear on both sides, so the test
score would describe a situation that never happens in production. A second risk is quiet
over-fitting to the test set: looking at the test score, changing something, and looking again.

## Options
1. Random 80/20 split - simple, but leaks time patterns and overstates accuracy.
2. K-fold cross-validation - more stable numbers, same leak, and 5-10x the training time on 21M rows.
3. **Split by time: train on the past, validate on the last week, test on the next month.**

## Decision
- Fit: 1 Jan - 22 Feb 2016 · Validation: 23-29 Feb 2016 · Test: March 2016 · Drift: January 2015.
- All model choices (objective, early stopping, price ranges) use the **validation week only**.
- The test month is scored **once**. Scoring writes a guard file
  (`models/test_evaluation.json`); the runner refuses to score again while it exists.

## Consequences
- The test result ($1.19 MAE, 89.5% within ±$2.50) is an honest estimate of the next month;
  validation and test agree within $0.02, which shows the model was not over-tuned.
- Only one validation week, so model comparisons carry some noise. Accepted: the winner beat
  the runner-up by $0.07 MAE, about 30 times the sampling noise of a 2.7M-trip week (about ±$0.0025).
- After the test is scored, the model cannot be changed without a new, later test month.
