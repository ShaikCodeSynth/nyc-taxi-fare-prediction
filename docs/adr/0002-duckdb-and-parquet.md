# ADR-0002: DuckDB on Parquet instead of pandas or Spark

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 02)

## Context
The raw data is 4 CSV files, 6.89 GB and 47.2 million trips. The project runs on one Windows
laptop with no cluster and no cloud budget (see `docs/business/assumptions_and_risks.md`).
pandas needs the whole table in memory and several copies during joins and group-bys.

## Options
1. **pandas** - familiar, but the full data does not fit in laptop memory.
2. **Spark** - built for this size and beyond, but needs a JVM and a cluster setup; heavy for one
   machine and slower than an in-process engine at this scale.
3. **DuckDB on Parquet** - an in-process SQL engine that streams columnar files larger than memory.

## Decision
Convert every CSV once to Parquet with DuckDB (6.89 GB → 0.88 GB), then do cleaning, profiling,
features and scoring as DuckDB SQL over Parquet. pandas is used only for small results.

## Consequences
- Every stage runs on the laptop; cleaning one month takes 12-16 seconds.
- The same SQL builds features for training and for a single live quote (see ADR-0007).
- SQL logic is tested through Python unit tests on small generated trips.
- At much larger scale (years of data, many writers) the pipeline would move to a warehouse or
  Spark. Because the logic is plain SQL, most of it would carry over.
