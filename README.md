# NYC Taxi Fare Prediction

Predict a taxi trip's fare **before the ride starts**, using only
information known at booking time (pickup/dropoff location and time).

**Result on an unseen month:** 89.5% of quotes within ±$2.50 of the meter fare, MAE $1.19,
43% better than a simple baseline, all 7 targets met; served by an API in under 30 ms per quote
and monitored monthly. **Start here: [final_report.md](docs/final_report.md).**

## Business Problem
Customers want to know the price upfront. A wrong estimate loses
customers (too high) or revenue (too low).

## Data
NYC TLC Yellow Taxi trip records: Jan 2015, Jan–Mar 2016
(47.2 million trips, 6.89 GB CSV).

## Project Status
| Stage | Name                         | Status      |
|-------|------------------------------|-------------|
| 00    | Environment Setup            | Done        |
| 01    | Business Understanding       | Done        |
| 02    | Data Ingestion               | Done        |
| 03    | Data Understanding           | Done        |
| 04    | Data Cleaning & Validation   | Done        |
| 05    | Exploratory Data Analysis    | Done        |
| 06    | Feature Engineering          | Done        |
| 07    | Modeling                     | Done        |
| 08    | Evaluation & Explainability  | Done        |
| 09    | Deployment                   | Done        |
| 10    | Monitoring & Final Report    | Done        |

## Business Understanding (Stage 01)
| Document | Content |
|----------|---------|
| [problem_statement.md](docs/business/problem_statement.md) | Problem, objective, target, scope |
| [stakeholders.md](docs/business/stakeholders.md) | Who is involved and how the model is used |
| [kpis_and_metrics.md](docs/business/kpis_and_metrics.md) | Business KPIs, model metrics, targets |
| [data_requirements.md](docs/business/data_requirements.md) | Columns, usage classes, quality rules |
| [assumptions_and_risks.md](docs/business/assumptions_and_risks.md) | Assumptions, risk register, constraints |
| [project_plan.md](docs/business/project_plan.md) | Stages, deliverables, milestones |

**Key targets:** ≥ 80% of estimates within ±$2.50 · MAE ≤ $2.00 · beat baseline by ≥ 25%

## Data Ingestion (Stage 02)
The 4 CSV files are converted to typed, zstd-compressed Parquet in `data/interim/`
with DuckDB (column `RateCodeID` renamed to `RatecodeID`, a `source_file`
column added). Every row is accounted for: CSV lines are counted independently
and compared with the Parquet row counts.

| File                    | Rows       | CSV     | Parquet |
|-------------------------|-----------:|--------:|--------:|
| yellow_tripdata_2015-01 | 12,748,986 | 1.85 GB | 256 MB  |
| yellow_tripdata_2016-01 | 10,906,858 | 1.59 GB | 204 MB  |
| yellow_tripdata_2016-02 | 11,382,049 | 1.66 GB | 212 MB  |
| yellow_tripdata_2016-03 | 12,210,952 | 1.78 GB | 228 MB  |
| **Total**               | **47,248,845** | **6.89 GB** | **0.88 GB** (−87%) |

## Data Understanding (Stage 03)
All 47,248,845 rows were profiled read-only with DuckDB (12 numeric, 5 categorical,
2 datetime columns), and the data quality rules were **measured, not applied**.
Full findings and decisions: [data_understanding_report.md](docs/data_understanding_report.md).

| Rule  | Check                         | Rows breaking it | %     |
|-------|-------------------------------|-----------------:|------:|
| DQ-01 | Coordinates outside NYC       | 870,884          | 1.843 |
| DQ-02 | Fare outside $2.50–$250       | 40,898           | 0.087 |
| DQ-03 | Passengers outside 1–6        | 8,441            | 0.018 |
| DQ-04 | Duration outside 1–180 min    | 443,535          | 0.939 |
| DQ-05 | Distance outside (0, 100] mi  | 282,698          | 0.598 |
| DQ-06 | No charge / dispute / voided  | 220,142          | 0.466 |
| DQ-07 | Pickup outside file month     | 0                | 0.000 |
| ANY   | At least one of DQ-01..07 (as measured in Stage 03) | 1,411,726 | 2.988 |
| DQ-09 | RatecodeID not 1/2/3/4/6 (added in Stage 04) | 141,719 | 0.300 |
| **ANY** | **At least one of DQ-01..07, DQ-09** | **1,453,791** | **3.077** |
| DQ-08 | Exact duplicate rows          | 386              | 0.001 |

DQ-09 was approved after the Stage 03 review, so the Stage 03 tables, which are
regenerated on every run, now include it.

**Key facts:** median fare $9.00, p99 $52.00 (JFK flat fare) · 772,525 pickups at GPS (0, 0) ·
fare errors from −$957.60 to $429,496.72 (meter overflow) · `RatecodeID = 99` not in the
data dictionary (1,342 rows) · 2015-01 has more errors than 2016 (3.18% vs 2.92%).
Result tables: `reports/tables/stage_03_*.csv`.

## Data Cleaning (Stage 04)
The approved rules DQ-01..DQ-09 are applied with the same code that measured them.
Clean rows go to `data/processed/` (sorted by pickup time); rejected rows go to
`data/quarantine/` with a `failed_rules` column, so nothing is deleted and every
removal can be explained.

| File                    | Input      | Clean      | Quarantined | %     |
|-------------------------|-----------:|-----------:|------------:|------:|
| yellow_tripdata_2015-01 | 12,748,986 | 12,332,504 | 416,482     | 3.27  |
| yellow_tripdata_2016-01 | 10,906,858 | 10,577,913 | 328,945     | 3.02  |
| yellow_tripdata_2016-02 | 11,382,049 | 11,039,311 | 342,738     | 3.01  |
| yellow_tripdata_2016-03 | 12,210,952 | 11,845,326 | 365,626     | 2.99  |
| **Total**               | **47,248,845** | **45,795,054** | **1,453,791** | **3.08** |

**Verified:** clean + quarantine = input for every file (0 rows lost) · the rules re-run on
the clean files find 0 violations and 0 duplicates · rule counts equal the Stage 03 measurements.
Summary table: `reports/tables/stage_04_cleaning_summary.csv`.

## Exploratory Data Analysis (Stage 05)
Six questions were fixed in `config.yaml` before exploring, each tied to a later decision.
Only the training months (Jan-Feb 2016, 21,617,224 trips) were explored; March 2016 stays
unseen. Full report: [eda_report.md](docs/eda_report.md).

| # | Question | Answer | Decision |
|---|----------|--------|----------|
| Q1 | Fare vs distance | r = 0.967; fare ≈ $4.48 + $2.71/mile | Baseline: linear fare on haversine distance |
| Q2 | Hour and weekday | A mile costs 65% more at 9:00 than at 4:00 (traffic) | Features: hour, day of week, weekend |
| Q3 | Airports | JFK median fare = flat $52; Newark drop-offs $67 | Features: 6 airport flags |
| Q4 | Passenger count | No effect ($5.25-$5.36 per mile for 1-6) | Dropped |
| Q5 | Drift 2015 vs 2016 | Small: +2.3% per mile, slower traffic | Drift check as planned |
| Q6 | Cleaning bias | Even by hour; Vendor 1 lost 2.6x more rows to GPS errors | Documented limitation |

![Fare vs distance](reports/figures/stage_05_02_fare_vs_distance.png)
![Fare per mile by hour](reports/figures/stage_05_03_fare_per_mile_by_hour.png)
![Airport fares](reports/figures/stage_05_05_airport_fares.png)

All 9 charts: `reports/figures/stage_05_*.png` · tables: `reports/tables/stage_05_*.csv`.

## Feature Engineering (Stage 06)
The 14 features approved in Stage 05 (`config.yaml`, `features`) are built with DuckDB from
booking-time columns only. A feature without an approved SQL expression is an error, so no
other column can reach the model.

| Group | Features |
|-------|----------|
| Location | pickup_longitude, pickup_latitude, dropoff_longitude, dropoff_latitude |
| Distance | haversine_miles (straight line from the coordinates, not the meter distance) |
| Time | hour, day_of_week, is_weekend |
| Airports | pickup_jfk, pickup_lga, pickup_ewr, dropoff_jfk, dropoff_lga, dropoff_ewr |

| Split | Month | Rows |
|-------|-------|-----:|
| Train | Jan + Feb 2016 | 21,617,224 |
| Test | Mar 2016 | 11,845,326 |
| Drift | Jan 2015 | 12,332,504 |

Haversine distance correlates 0.940 with the fare (meter distance: 0.966, but known only
after the trip); real routes are a median 1.31x the straight line. Output: `data/features/`;
every file verified (rows = Stage 04, approved columns only, 0 missing, 0 out of range).

## Modeling (Stage 07)
The training months are split by time: trips before 23 Feb 2016 **fit** the models
(18,898,552), the last week of February is the **validation** week (2,718,672) used for
early stopping and model choice. The test month (March) is not read in this stage.

| Model | Trees | MAE | RMSE | Within ±$2.50 | Over-quote > $5 | Targets met |
|-------|------:|----:|-----:|--------------:|----------------:|------------:|
| Baseline: $4.13 + $3.92 × straight-line mile | - | $2.07 | $3.32 | 75.3% | 1.69% | 3/7 |
| LightGBM, squared error (`regression`) | 4,382 | $1.24 | $2.33 | 89.3% | 0.54% | 7/7 |
| **LightGBM, `huber` (selected)** | 10,000 | **$1.17** | $2.35 | **89.7%** | **0.21%** | **7/7** |

- **Selected:** LightGBM huber - lowest validation MAE, **43.6% better than the baseline**
  (target ≥ 25%). Record: `models/selected_model.json`.
- A first try-out on a 2M-trip sample dropped the `regression_l1` objective (too slow).
- Huber used all 10,000 trees while still improving by ~$0.0005 per 250 trees; accepted as is
  (`config.yaml`, `accepted_at_cap`).
- Every saved model is reloaded and scored again before selection; the MAE must match.

Full results, decisions and limitations: [modeling_report.md](docs/modeling_report.md).

## Evaluation & Explainability (Stage 08)
The selected model was scored **once** on the unseen test month (March 2016, 11,845,326 trips).
A guard file (`models/test_evaluation.json`) stops the test month from being scored again.

| Metric | Validation week | **Test month** | Baseline (test) | Target |
|--------|----------------:|---------------:|----------------:|--------|
| MAE | $1.17 | **$1.19** | $2.10 | ≤ $2.00 ✓ |
| Within ±$2.50 | 89.7% | **89.5%** | 74.8% | ≥ 80% ✓ |
| Over-quote > $5 | 0.21% | **0.21%** | 1.73% | ≤ 5% ✓ |
| Under-quote > $5 | 2.82% | **2.83%** | 5.87% | ≤ 5% ✓ |
| Gain over baseline | 43.6% | **43.4%** | - | ≥ 25% ✓ |

- **7 of 7 targets met** on unseen data; the test result matches validation (no over-tuning).
- **Drift check passed:** January 2015 MAE only **+0.4%** above March 2016 (limit +20%).
- **Drivers (SHAP):** distance moves a quote by $5.66 on average, hour by $0.58, location by $0.30-$0.42.
- **Weak spots:** Newark (51.6% within ±$2.50) and LaGuardia (69.2%) trips, and the 557 trips
  over 20 miles. Vendor 1 and Vendor 2 are equally accurate (D-6 confirmed).

![Errors by airport, vendor and GPS noise](reports/figures/stage_08_05_error_by_group.png)
![Feature importance](reports/figures/stage_08_06_feature_importance.png)

Full analysis and recommendations: [evaluation_report.md](docs/evaluation_report.md).

## Deployment (Stage 09)
The model is served as a **fare quote API** (FastAPI) and a **demo app** (Streamlit), both using
one quote service that builds the features with the **same SQL as training**.

| Status | When | Fare shown |
|--------|------|-----------|
| `ok` | normal trip | yes, with a price range |
| `wide_range` | LaGuardia or Newark trip | yes, with a wider range and a message |
| `no_quote` | same place, or over 20 miles in a straight line | no |
| `refused` | invalid input, or outside New York City | no |

- **Price ranges** from validation-week errors (10th-90th percentile per group):
  normal -$1.10 / +$2.17, LaGuardia -$2.18 / +$5.24, Newark -$3.93 / +$7.50.
- **No training/serving skew:** 1,000 test trips re-quoted from booking inputs equal the Stage 08
  predictions (within 1e-6).
- **Speed:** 500 quotes over HTTP, p50 22.6 ms, p95 28.5 ms, max 70.7 ms (target < 100 ms ✓).
- Example: Times Square → JFK, weekday 17:30 → **$51.92** (2016 flat fare $52).

```powershell
uvicorn app.api:app --host 127.0.0.1 --port 8000   # API; docs at http://127.0.0.1:8000/docs
streamlit run app\streamlit_app.py                 # demo app at http://localhost:8501
```

Details, decisions and limits: [deployment_report.md](docs/deployment_report.md).

## Monitoring (Stage 10)
Every new month is compared with the reference month (March 2016, all trips). Input checks need
no meter fare, so they warn early; accuracy and price-range checks follow once fares are known.

| Check | Warning / alert |
|-------|-----------------|
| Input drift (PSI): distance, hour, weekday, trip group | > 0.10 / > 0.25 |
| MAE change; within ±$2.50; quotes > $5 off | alert: +20%, < 80%, > 5% (Stage 01 targets) |
| Within ±$2.50 per trip group | warning: 5 points below reference |
| Meter fares inside the price range | warning: below 70% (designed for 80%) |
| Share of no-quote trips | warning: doubles |

**Rule:** any alert → retrain; warnings two months in a row → investigate.

**Example month, January 2015: 16 of 16 checks OK → no action.** All PSI ≤ 0.043, MAE +0.4%.
The closest check to its limit is the price range (73-76% of fares inside): the first thing to watch.

![Price-range coverage](reports/figures/stage_10_03_range_coverage.png)

## Final Report
The whole project on one page - problem, data, model, results, deployment, monitoring, limits
and next steps: [final_report.md](docs/final_report.md).

## Project Structure
```
nyc-taxi-fare-prediction/
├── app/              Streamlit app and API (Stage 09)
├── configs/          config.yaml - all paths and settings
├── data/
│   ├── raw/          original CSV files (never edited)
│   ├── interim/      Parquet after ingestion
│   ├── processed/    cleaned data
│   ├── features/     model-ready data
│   ├── predictions/  saved test and drift predictions (Stage 08)
│   └── quarantine/   rejected rows
├── docs/
│   ├── business/     problem statement, KPIs
│   ├── guides/       numbered PDF guide per stage
│   ├── data_understanding_report.md   Stage 03 findings and decisions
│   ├── eda_report.md                  Stage 05 answers and feature decisions
│   ├── modeling_report.md             Stage 07 models, results and selection
│   ├── evaluation_report.md           Stage 08 test results, errors, drivers, drift
│   ├── deployment_report.md           Stage 09 quote service, API, app, speed
│   └── final_report.md                the whole project on one page (start here)
├── logs/             one log file per stage
├── models/           trained models
├── notebooks/        exploration notebooks
├── reports/          figures and tables (tables/: stage result CSVs)
├── scripts/          one runner script per stage
├── src/nyc_taxi_fare/  Python package (all reusable code)
└── tests/            unit and integration tests
```

## Setup
Requirements: Windows, Miniconda/Anaconda.

```powershell
# 1. go to the project folder
cd C:\Users\it\Desktop\coding_smith\nyc-taxi-fare-prediction

# 2. create the environment (first time only, ~10 min)
conda env create --prefix .\ds_env -f environment.yml

# 3. activate it (every new terminal)
conda activate .\ds_env

# 4. put the 4 yellow_tripdata_*.csv files in data\raw\

# 5. run the tests
python -m pytest tests -v

# 6. verify the setup (writes logs\stage_00_environment_check.log)
python scripts\run_stage_00_environment_check.py

# 7. verify the business understanding (writes logs\stage_01_business_check.log)
python scripts\run_stage_01_business_check.py

# 8. convert the raw CSVs to Parquet (~35 s; writes logs\stage_02_data_ingestion.log)
python scripts\run_stage_02_data_ingestion.py

# 9. profile the data and measure quality rules (~2.5 min; writes logs\stage_03_data_understanding.log)
python scripts\run_stage_03_data_understanding.py

# 10. apply the approved quality rules (~1.5 min; writes data\processed, data\quarantine)
python scripts\run_stage_04_data_cleaning.py

# 11. explore the training data: 8 tables and 9 charts (~30 s; writes logs\stage_05_eda.log)
python scripts\run_stage_05_eda.py

# 12. build the 14 model features per month (~30 s; writes data\features)
python scripts\run_stage_06_feature_engineering.py

# 13. train the baseline and LightGBM models, pick the best (~2.5 h; writes models\)
python scripts\run_stage_07_model_training.py

# 14. score the test month ONCE (~80 min; refuses to run again: models\test_evaluation.json)
python scripts\run_stage_08_test_scoring.py

# 15. error analysis, SHAP, drift check and 7 charts (~20 min)
python scripts\run_stage_08_evaluation.py

# 16. price ranges per trip group from the validation week (~1 min; writes models\quote_ranges.json)
python scripts\run_stage_09_quote_ranges.py

# 17. start the fare quote API (docs at http://127.0.0.1:8000/docs; Ctrl+C to stop)
uvicorn app.api:app --host 127.0.0.1 --port 8000

# 18. API latency test: starts its own server, 500 quotes, target p95 < 100 ms
python scripts\run_stage_09_latency_test.py

# 19. demo app: fare, price range, warnings and a map (opens http://localhost:8501)
streamlit run app\streamlit_app.py

# 20. monthly monitoring: January 2015 vs March 2016, 16 checks and a decision (~30 s)
python scriptsun_stage_10_monitoring.py
```

> Note: the environment uses only the `defaults` conda channel
> (conda-forge DLLs are blocked by Windows Smart App Control on this machine).

## Documentation
Step-by-step PDF guides are in `docs/guides/`:
- `00_NYC_Taxi_Environment_Setup_Guide.pdf`
- `01_NYC_Taxi_Business_Understanding_Guide.pdf`
- `02_NYC_Taxi_Data_Ingestion_Guide.pdf`
- `03_NYC_Taxi_Data_Understanding_Guide.pdf`
- `04_NYC_Taxi_Data_Cleaning_Guide.pdf`
- `05_NYC_Taxi_Exploratory_Data_Analysis_Guide.pdf`
- `06_NYC_Taxi_Feature_Engineering_Guide.pdf`
- `07_NYC_Taxi_Modeling_Guide.pdf`
- `08_NYC_Taxi_Evaluation_Guide.pdf`
- `09_NYC_Taxi_Deployment_Guide.pdf`
- `10_NYC_Taxi_Monitoring_Guide.pdf`
