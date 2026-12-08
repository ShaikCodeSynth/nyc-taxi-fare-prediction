# Architecture Decision Records

Each record explains one decision that shaped the project: the context, the options that were
considered, what was chosen and what it costs. Format after Michael Nygard's
[ADR template](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions).

A record is never edited to change its decision. If a decision changes, a new record replaces it
and the old one is marked *Superseded by ADR-00xx*.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-time-based-split.md) | Split the data by time, and score the test month once | Accepted |
| [0002](0002-duckdb-and-parquet.md) | DuckDB on Parquet instead of pandas or Spark | Accepted |
| [0003](0003-booking-time-features-only.md) | Only booking-time features; no meter distance | Accepted |
| [0004](0004-lightgbm-huber-loss.md) | LightGBM with Huber loss as the production model | Accepted |
| [0005](0005-price-range-from-validation-errors.md) | Price range from validation-week error percentiles per trip group | Accepted |
| [0006](0006-refuse-rather-than-guess.md) | Refuse or warn instead of quoting where the model is weak | Accepted |
| [0007](0007-one-feature-recipe-for-training-and-serving.md) | One feature recipe for training and serving, proved by a parity test | Accepted |
| [0008](0008-model-as-verified-release-asset.md) | Ship the model as a checksummed release asset, not in git | Accepted |
| [0009](0009-monitoring-reference-uses-all-trips.md) | Monitoring compares against all reference trips, not a sample | Accepted |
