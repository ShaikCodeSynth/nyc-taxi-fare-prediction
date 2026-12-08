# ADR-0009: Monitoring compares against all reference trips, not a sample

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 10, changed during Step 2)

## Context
Each month, the monitoring compares a new month with a reference month (March 2016, the
honestly scored test month). The first version used a 1-million-trip sample on **both** sides.
That sample held only about 1,500 Newark trips. By chance it gave Newark 54.1% within ±$2.50,
against 51.2% on all trips, so January 2015 raised a **false** Newark warning.

## Options
1. Keep the samples and widen the limits for small groups - hides real problems in those groups.
2. Use a larger sample - less noise, but the noise is still there and still unmeasured.
3. **Use all reference trips** (computed once per model) and keep sampling the new month.

## Decision
Option 3: `monitoring.reference_sample_rows: null` in the config. The limits were **not** changed.
The new month is still a fixed 1M-trip sample (MAE precise to about ±$0.004).

## Consequences
- The yardstick carries no sampling noise; the false warning disappeared and January 2015 passes
  all 16 checks.
- The reference costs one full pass over 11.8M trips, once per model version.
- Lesson recorded: with group-level checks, the smallest group decides how big a sample must be.
