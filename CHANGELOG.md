# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-07

First complete release: all 11 stages (00-10) of the project, from raw data to a monitored
quote service.

### Results on the unseen test month (March 2016, 11,845,326 trips)
- 89.5% of quotes within ±$2.50 of the meter fare (target ≥ 80%)
- Mean absolute error $1.19 (target ≤ $2.00), 43% better than the baseline (target ≥ 25%)
- All 7 business and model targets met; accuracy on January 2015 only +0.4% (drift limit +20%)
- 28.5 ms per quote over HTTP (p95; target < 100 ms)

### Added
- **Data pipeline:** 47.2M trips converted to Parquet with DuckDB; 9 data quality rules
  measured, approved and applied; 3.08% of rows quarantined with the rule they broke.
- **Analysis:** 6 pre-registered EDA questions, each tied to a feature or model decision.
- **Features:** 14 booking-time features built with one SQL recipe for training and serving.
- **Model:** LightGBM with Huber loss, selected on a time-based validation week.
- **Evaluation:** test month scored once behind a guard file; error analysis by segment,
  SHAP explanations, drift check on January 2015.
- **Deployment:** quote service with price ranges and business rules; FastAPI service
  (`/quote`, `/health`, `/model-info`); Streamlit demo app with a map.
- **Monitoring:** 16 monthly checks (input drift PSI, accuracy, price-range coverage,
  no-quote share) with a retrain rule.
- **Documentation:** final report, 6 stage reports, 11 step-by-step PDF guides.
- **Quality:** 290 automated tests, including leakage guards and a training/serving parity test.

[1.0.0]: https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction/releases/tag/v1.0.0
