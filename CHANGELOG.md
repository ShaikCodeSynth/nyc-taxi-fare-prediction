# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

Senior engineering documentation.

### Added
- Model card (`docs/model_card.md`): intended and out-of-scope uses, per-group performance,
  explanations, fairness notes and caveats.
- Nine architecture decision records (`docs/adr/`): each decision with its context, the options
  rejected and the consequences.
- System design (`docs/system_design.md`), business impact and cost
  (`docs/business_impact.md`) and a staged rollout plan with guardrails and rollback
  (`docs/rollout_plan.md`).
- `tests/unit/test_docs.py` (31 tests): every relative link resolves, every ADR is indexed and
  complete, and the headline numbers match the committed result tables.

### Changed
- Dashboard: the price range is a clean card zoomed to the quote; labels no longer overlap.

## [1.1.0] - 2026-12-07

Live demo release.

### Added
- The demo app can run on a fresh server (Streamlit Community Cloud): the model file is
  attached to this release (`lightgbm_huber.txt.xz`, 64.9 MB) and downloaded once on the
  first start, refused unless its SHA-256 matches (`serving/model_store.py`, 6 unit tests).
- Streamlit theme in the project colours (`.streamlit/config.toml`).
- GitHub Actions CI, a 2,000-trip data sample, a visual tour and a request-flow diagram
  in the README; pinned `requirements.txt`.

### Changed
- Integration tests skip cleanly on a fresh clone without the data or model files.
- The step-by-step PDF guides are no longer published (personal notes).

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
- **Documentation:** final report and 6 stage reports.
- **Quality:** 290 automated tests, including leakage guards and a training/serving parity test.

[1.1.0]: https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction/releases/tag/v1.1.0
[1.0.0]: https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction/releases/tag/v1.0.0
