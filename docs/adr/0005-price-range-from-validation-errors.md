# ADR-0005: Price range from validation-week error percentiles per trip group

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 09)

## Context
A single number hides how certain a quote is. A JFK flat fare is almost exact; a Newark trip
can be off by many dollars. Riders and Product need a range that means the same thing everywhere:
"about 8 in 10 real fares fall inside".

## Options
1. **Fixed ±$2.50** - simple, but too wide for short trips and too narrow at airports.
2. **Quantile regression models** (a 10th and a 90th percentile model) - a range per trip, but two
   more 10,000-tree models to train, ship and monitor.
3. **Conformal-style offsets:** take the model's own errors on held-out data, per trip group, and
   use their 10th and 90th percentiles as offsets around the quote.

## Decision
Option 3. Errors measured on the **validation week** (never the test month), up to 20,000 trips
per group, seed 42:

| Group | Range around the quote | Built from |
|---|---|--:|
| Normal | -$1.10 / +$2.17 | 20,000 trips |
| LaGuardia | -$2.18 / +$5.24 | 20,000 trips |
| Newark | -$3.93 / +$7.50 | 3,807 trips (all) |

The range is skewed upwards because the model under-quotes more often than it over-quotes.

## Consequences
- No extra model; the range costs a dictionary lookup per quote.
- Coverage is a group average, not a promise for each trip.
- Coverage depends on the error distribution staying the same. It is checked every month
  (warning below 70%); on January 2015 it was 73-76% - the monitoring check closest to its limit.
  Rebuilding the ranges is part of every retraining.
