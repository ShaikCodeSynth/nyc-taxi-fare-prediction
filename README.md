<div align="center">

![NYC Taxi Upfront Fare Prediction](docs/assets/banner.png)

# NYC Taxi Upfront Fare Prediction

**Quote a New York taxi fare _before_ the ride - from pickup, dropoff and time only.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-1.5-FFC107?style=for-the-badge&logo=duckdb&logoColor=black)
![LightGBM](https://img.shields.io/badge/LightGBM-4.7-2BB673?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/FastAPI-0.138-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.67-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)

[![tests](https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction/actions/workflows/tests.yml/badge.svg)](https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction/actions/workflows/tests.yml)
![Tests](https://img.shields.io/badge/test%20suite-328%20tests-2BB673?style=flat-square)
![Stages](https://img.shields.io/badge/stages-11%2F11%20done-257DE0?style=flat-square)
![Targets](https://img.shields.io/badge/business%20targets-7%2F7%20met-F47230?style=flat-square)
![Latency](https://img.shields.io/badge/latency-p95%2029%20ms-8B5CF6?style=flat-square)
![Method](https://img.shields.io/badge/method-CRISP--DM-555555?style=flat-square)
[![Release](https://img.shields.io/badge/release-v1.1.0-0F1B2D?style=flat-square)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-FFC107?style=flat-square)](LICENSE)

[![Live demo](https://img.shields.io/badge/%F0%9F%9A%80%20LIVE%20DEMO-Open%20the%20dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://nyc-taxi-fare-prediction-etzoqcgflhbby65m7fzmce.streamlit.app)

[**Final report**](docs/final_report.md) ·
[**Model card**](docs/model_card.md) ·
[**Design decisions**](docs/adr/README.md) ·
[Results](#-results-at-a-glance) ·
[Pipeline](#-pipeline) ·
[Live demo](#-live-demo) ·
[Visual tour](#-visual-tour) ·
[Quick start](#-quick-start) ·
[Stage details](#-stage-by-stage-details) ·
[Engineering docs](#-engineering-docs) ·
[Reports](#-documentation)

</div>

---

## 🚕 The problem

Passengers want to know the price before they book. A quote that is too high loses customers;
one that is too low loses revenue. This project predicts the **metered fare** from information
known at booking time - pickup and dropoff location and time - using **47.2 million** NYC TLC
yellow-taxi trips (January 2015, January-March 2016, 6.89 GB).

👀 **See the data:** [2,000 real test-month trips with their quotes](data/sample/test_month_sample.csv)
([column guide](data/sample/README.md)).

## 📊 Results at a glance

Scored **once** on a month the model never saw (March 2016, 11,845,326 trips):

| | Metric | Model | Baseline | Target | |
|:-:|--------|------:|---------:|-------:|:-:|
| 🎯 | Quotes within ±$2.50 | **89.5%** | 74.8% | ≥ 80% | ✅ |
| 📉 | Mean absolute error | **$1.19** | $2.10 | ≤ $2.00 | ✅ |
| 🚀 | Improvement over baseline | **43%** | - | ≥ 25% | ✅ |
| ⬆️ | Quotes > $5 too high | **0.21%** | 1.73% | ≤ 5% | ✅ |
| ⬇️ | Quotes > $5 too low | **2.83%** | 5.87% | ≤ 5% | ✅ |
| 📈 | R² | **0.943** | - | ≥ 0.85 | ✅ |
| 🕰️ | Accuracy change on Jan 2015 (drift) | **+0.4%** | - | ≤ +20% | ✅ |
| ⚡ | Time per quote (p95, HTTP) | **28.5 ms** | - | < 100 ms | ✅ |

**Where it is weaker, it says so:** Newark and LaGuardia trips get a wider price range and a
message; trips over 20 miles get no automatic quote.

## 🔄 Pipeline

```mermaid
flowchart LR
    A[("🗂️ Raw CSV<br/>47.2M trips")] --> B["📥 Ingest<br/>DuckDB → Parquet"]
    B --> C["🧹 Clean<br/>9 quality rules<br/>3.08% quarantined"]
    C --> D["🔍 Explore<br/>6 questions"]
    D --> E["🧩 Features<br/>14 booking-time"]
    E --> F["🤖 Model<br/>LightGBM huber"]
    F --> G["🧪 Evaluate<br/>test month, once"]
    G --> H["🚀 Serve<br/>FastAPI + Streamlit"]
    H --> I["📡 Monitor<br/>16 monthly checks"]
    I -. retrain rule .-> F

    classDef data fill:#257DE0,stroke:#1a5fb0,color:#fff
    classDef prep fill:#F47230,stroke:#c4561f,color:#fff
    classDef model fill:#2BB673,stroke:#1f8a56,color:#fff
    classDef ops fill:#8B5CF6,stroke:#6a3fd1,color:#fff
    class A,B data
    class C,D,E prep
    class F,G model
    class H,I ops
```

## 📸 Visual tour

<table>
<tr>
<td width="50%"><img src="reports/figures/stage_05_09_pickup_density_map.png" alt="Pickup density map"><br><sub><b>Where trips start</b> - Manhattan plus the airports (1M trips)</sub></td>
<td width="50%"><img src="reports/figures/stage_08_01_predicted_vs_actual.png" alt="Quotes vs meter fares"><br><sub><b>Quotes vs meter fares</b> on the unseen test month</sub></td>
</tr>
<tr>
<td><img src="reports/figures/stage_05_03_fare_per_mile_by_hour.png" alt="Fare per mile by hour"><br><sub><b>Traffic costs money</b> - a mile costs 65% more at 9:00 than at 4:00</sub></td>
<td><img src="reports/figures/stage_08_06_feature_importance.png" alt="Feature importance"><br><sub><b>What drives a quote</b> - SHAP values: distance first, then time and place</sub></td>
</tr>
<tr>
<td><img src="reports/figures/stage_08_05_error_by_group.png" alt="Errors by group"><br><sub><b>Where it is harder</b> - airports, vendors and GPS noise</sub></td>
<td><img src="reports/figures/stage_10_03_range_coverage.png" alt="Price range coverage"><br><sub><b>Monitoring</b> - do the price ranges still hold in a new month?</sub></td>
</tr>
</table>

## ✨ Highlights

| | |
|---|---|
| 🛡️ **No leakage** | Only booking-time features; the meter distance is kept for evaluation only, and tests prove it never reaches the model. |
| 🔒 **Honest test** | The test month is scored **once** - a guard file blocks a second scoring. |
| 🔁 **No training/serving skew** | The API builds features with the training SQL; 1,000 trips re-quoted match the evaluation within 1e-6. |
| 💲 **Price ranges** | Every quote comes with a range from validation-week errors (about 80% of fares fall inside). |
| 📡 **Monitoring** | Input drift (PSI), accuracy and range checks with a clear retrain rule. |
| 🧾 **Traceable** | Every plan is fixed in `config.yaml` before the results; every change is recorded with its reason. |
| ✅ **Tested** | 328 automated tests; a written report for every major stage. |
| 🏛️ **Engineered like production** | Model card, 9 architecture decision records, system design, business case and a staged rollout plan with rollback. |

## 🧰 Tech stack

| Area | Tools |
|------|-------|
| Data processing | DuckDB, Parquet (zstd), pandas, NumPy |
| Modelling | LightGBM (Huber loss), SHAP values via LightGBM |
| Serving | FastAPI, Pydantic, Uvicorn, Streamlit, pydeck |
| Quality | pytest (unit + integration), enterprise-style logs |
| Reporting | matplotlib, reportlab (step-by-step PDF guides, kept locally) |
| Environment | conda (`environment.yml`) or pip (`requirements.txt`), Windows / PowerShell |
| CI | GitHub Actions - the test suite runs on every push |

## 🚀 Live demo

**Try it now: [nyc-taxi-fare-prediction-etzoqcgflhbby65m7fzmce.streamlit.app](https://nyc-taxi-fare-prediction-etzoqcgflhbby65m7fzmce.streamlit.app)** - plan a trip and get the upfront
fare, its price range, a 3D trip map, the fare at every hour of the day, a week × hour price
heatmap and the model's test results. (Free hosting: if the app is asleep, click *wake up* and
wait about a minute.)

## 🚦 Quick start

> The data and the trained model files are not in the repository (too large for GitHub).
> Download the four `yellow_tripdata_*.csv` files into `data/raw/`, then follow the
> [full setup](#-setup) - it rebuilds everything, step by step.

```powershell
git clone https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction.git
cd nyc-taxi-fare-prediction
conda env create --prefix .\ds_env -f environment.yml   # once, ~10 min
conda activate .\ds_env

# ... build the data and the model: setup steps 4-16 below ...

uvicorn app.api:app --host 127.0.0.1 --port 8000    # API → http://127.0.0.1:8000/docs
streamlit run app\streamlit_app.py                  # demo app → http://localhost:8501
python -m pytest tests                              # 328 tests
```

Example request:

```http
POST /quote
Content-Type: application/json

{ "pickup_latitude": 40.7580, "pickup_longitude": -73.9855,
  "dropoff_latitude": 40.6413, "dropoff_longitude": -73.7781,
  "pickup_datetime": "2016-03-15T17:30:00" }
```

→ Times Square to JFK on a weekday at 17:30: **$51.92** (the 2016 flat fare was $52), with a price range and status `ok`.

### 🧭 How one quote is made

```mermaid
flowchart LR
    R(["📱 Request<br/>pickup · dropoff · time"]) --> V{"✔️ Valid input?"}
    V -- no --> X1["⛔ 422 error"]
    V -- yes --> N{"🗽 Inside NYC?"}
    N -- no --> X2["🚫 refused"]
    N -- yes --> F["🧩 14 features<br/>same SQL as training"]
    F --> D{"📏 0.01-20 miles?"}
    D -- no --> X3["✋ no_quote"]
    D -- yes --> M["🤖 LightGBM<br/>quote"]
    M --> G{"✈️ LaGuardia or<br/>Newark?"}
    G -- yes --> W["💲 wide_range<br/>quote + wider range + message"]
    G -- no --> OK["✅ ok<br/>quote + price range"]

    classDef start fill:#257DE0,stroke:#1a5fb0,color:#fff
    classDef step fill:#8B5CF6,stroke:#6a3fd1,color:#fff
    classDef good fill:#2BB673,stroke:#1f8a56,color:#fff
    classDef warn fill:#F47230,stroke:#c4561f,color:#fff
    classDef stop fill:#6B7280,stroke:#4b5563,color:#fff
    class R start
    class F,M step
    class OK good
    class W warn
    class X1,X2,X3 stop
```

## 📋 Project status

| Stage | Name | Status |
|:-----:|------|:------:|
| 00 | Environment Setup | ✅ Done |
| 01 | Business Understanding | ✅ Done |
| 02 | Data Ingestion | ✅ Done |
| 03 | Data Understanding | ✅ Done |
| 04 | Data Cleaning & Validation | ✅ Done |
| 05 | Exploratory Data Analysis | ✅ Done |
| 06 | Feature Engineering | ✅ Done |
| 07 | Modeling | ✅ Done |
| 08 | Evaluation & Explainability | ✅ Done |
| 09 | Deployment | ✅ Done |
| 10 | Monitoring & Final Report | ✅ Done |

---

## 📚 Stage-by-stage details

### Business Understanding (Stage 01)
| Document | Content |
|----------|---------|
| [problem_statement.md](docs/business/problem_statement.md) | Problem, objective, target, scope |
| [stakeholders.md](docs/business/stakeholders.md) | Who is involved and how the model is used |
| [kpis_and_metrics.md](docs/business/kpis_and_metrics.md) | Business KPIs, model metrics, targets |
| [data_requirements.md](docs/business/data_requirements.md) | Columns, usage classes, quality rules |
| [assumptions_and_risks.md](docs/business/assumptions_and_risks.md) | Assumptions, risk register, constraints |
| [project_plan.md](docs/business/project_plan.md) | Stages, deliverables, milestones |

**Key targets:** ≥ 80% of estimates within ±$2.50 · MAE ≤ $2.00 · beat baseline by ≥ 25%

### Data Ingestion (Stage 02)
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

### Data Understanding (Stage 03)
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

### Data Cleaning (Stage 04)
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

### Exploratory Data Analysis (Stage 05)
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

### Feature Engineering (Stage 06)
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

### Modeling (Stage 07)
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

### Evaluation & Explainability (Stage 08)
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

### Deployment (Stage 09)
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

### Monitoring (Stage 10)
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

### Final Report
The whole project on one page - problem, data, model, results, deployment, monitoring, limits
and next steps: [final_report.md](docs/final_report.md).

---

## 🗂️ Project Structure
```
nyc-taxi-fare-prediction/
├── .github/workflows/  CI: the test suite runs on every push
├── app/              Streamlit app and API (Stage 09)
├── configs/          config.yaml - all paths and settings
├── data/
│   ├── raw/          original CSV files (never edited)
│   ├── interim/      Parquet after ingestion
│   ├── processed/    cleaned data
│   ├── features/     model-ready data
│   ├── predictions/  saved test and drift predictions (Stage 08)
│   ├── quarantine/   rejected rows
│   └── sample/       2,000-trip sample shown on GitHub (in git)
├── docs/
│   ├── business/     problem statement, KPIs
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

## 🔧 Setup
Requirements: Windows, Miniconda/Anaconda.

```powershell
# 1. get the code and go to the project folder
git clone https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction.git
cd nyc-taxi-fare-prediction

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
python scripts\run_stage_10_monitoring.py
```

> Note: the environment uses only the `defaults` conda channel
> (conda-forge DLLs are blocked by Windows Smart App Control on this machine).

## 🧭 Engineering docs

What a reviewer, a hiring manager or a sponsor would ask before trusting the model in production:

| Document | Answers |
|----------|---------|
| 🪪 [Model card](docs/model_card.md) | What the model is for, what it must not be used for, how it performs per group, fairness and caveats |
| 📐 [Architecture decision records](docs/adr/README.md) | Why a time split, DuckDB, booking-time features only, Huber loss, price ranges, limits, one feature recipe, checksummed releases - with the options rejected |
| 🏗️ [System design](docs/system_design.md) | Offline and online architecture, request path, model lifecycle, failure modes, demo vs production |
| 💰 [Business impact and cost](docs/business_impact.md) | 1.74M fewer wrong quotes a month vs a simple rule; what that is worth; what it costs to run |
| 🚦 [Rollout plan](docs/rollout_plan.md) | Retrain → shadow → A/B test with guardrails → ramp, with a kill switch and owners |

Every number in these pages comes from a committed result table, and `tests/unit/test_docs.py`
fails if a headline number or a link goes out of date.

## 📄 Documentation
Reports, from first to last:

| Document | Content |
|----------|---------|
| [final_report.md](docs/final_report.md) | The whole project on one page - start here |
| [docs/business/](docs/business/) | Stage 01: problem, stakeholders, KPIs, data requirements, risks, plan |
| [data_understanding_report.md](docs/data_understanding_report.md) | Stage 03: profiling findings and data quality decisions |
| [eda_report.md](docs/eda_report.md) | Stage 05: six questions, answers and feature decisions |
| [modeling_report.md](docs/modeling_report.md) | Stage 07: models, validation results and selection |
| [evaluation_report.md](docs/evaluation_report.md) | Stage 08: test results, errors, drivers, drift |
| [deployment_report.md](docs/deployment_report.md) | Stage 09: quote service, API, app, speed |
| [CHANGELOG.md](CHANGELOG.md) | Version history |

## 📜 License and author

Released under the [MIT License](LICENSE) - free to use, change and share with attribution.
Version history: [CHANGELOG.md](CHANGELOG.md).

**Shaik Basha** · [GitHub @ShaikCodeSynth](https://github.com/ShaikCodeSynth)

Data: [NYC Taxi & Limousine Commission trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
(public data; not included in this repository).
