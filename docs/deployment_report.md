# Deployment Report - Stage 09

**Project:** NYC Taxi Upfront Fare Prediction
**Date:** 2026-12-07
**Model:** `lightgbm_huber` (selected in Stage 07, tested once in Stage 08)
**Decision carried in:** Stage 08 "Go with limits" - quote automatically, with wider ranges for
LaGuardia and Newark and no automatic quote above 20 miles.

---

## 1. What was delivered

| Part | File | What it does |
|------|------|--------------|
| Quote service | `src/nyc_taxi_fare/serving/quote.py` | Pickup, dropoff and time in; quote, price range, group and messages out |
| Price ranges | `scripts/run_stage_09_quote_ranges.py` → `models/quote_ranges.json` | Range per trip group, from validation-week errors |
| API | `app/api.py` | FastAPI: `POST /quote`, `GET /health`, `GET /model-info` |
| Demo app | `app/streamlit_app.py` | Form, quote, range, warnings and a map |
| Latency test | `scripts/run_stage_09_latency_test.py` → `reports/tables/stage_09_latency.csv` | 500 quotes through a real HTTP server |

Run commands (ds_env activated, project root):

```powershell
python scripts\run_stage_09_quote_ranges.py          # once, ~1 min
uvicorn app.api:app --host 127.0.0.1 --port 8000     # API, docs at /docs
streamlit run app\streamlit_app.py                   # demo app, http://localhost:8501
python scripts\run_stage_09_latency_test.py          # speed test
```

## 2. How one quote is made

1. **Check the input.** All four coordinates must be numbers and the time a valid date.
   The API rejects bad input with HTTP 422 before it reaches the model.
2. **Service area.** Pickup and dropoff must lie inside the NYC box used for cleaning
   (latitude 40.5-41.0, longitude -74.3 to -73.7). Otherwise: **refused**.
3. **Build the 14 features** with the **same DuckDB SQL as training**
   (`feature_select_list`), so there is no training/serving skew.
4. **Distance rules.** Straight line under 0.01 miles (same place) or over 20 miles: **no quote**
   (Stage 08: the 557 trips over 20 miles were under-quoted by about $16).
5. **Predict** with the selected model and add the price range of the trip group.
   The low end never goes below $0.
6. **Airport warning.** LaGuardia and Newark trips get status **wide_range** and a message.

| Status | Meaning | Fare shown |
|--------|---------|-----------|
| `ok` | Normal quote | Yes |
| `wide_range` | LaGuardia or Newark trip, wider range | Yes |
| `no_quote` | Same place, or over 20 miles | No |
| `refused` | Invalid input or outside NYC | No |

## 3. Price ranges

From the validation week (2016-02-23 to 02-29), never from the test month. Per group, the
10th and 90th percentiles of the model error give the range, so about 80% of real fares fall
inside it. Fixed sample of 20,000 trips per group (seed 42); Newark has only 3,807, so all are used.

| Group | Range around the quote | Trips used | Within ±$2.50 (validation) | Within ±$2.50 (test, Stage 08) |
|-------|-----------------------:|-----------:|---------------------------:|-------------------------------:|
| normal | -$1.10 / +$2.17 | 20,000 | 90.5% | - |
| LaGuardia | -$2.18 / +$5.24 | 20,000 | 70.6% | 69.2% |
| Newark | -$3.93 / +$7.50 | 3,807 | 52.5% | 51.6% |

The ranges are asymmetric because the model under-quotes more often than it over-quotes
(traffic adds time the model cannot see). The validation rates for LaGuardia and Newark agree
with the independent test-month rates, so the ranges should hold.

## 4. Evidence that it works

| Check | Test | Result |
|-------|------|--------|
| Rules, statuses, ranges, invalid input | `tests/unit/test_quote_service.py` (stand-in model) | 16 passed |
| **Training/serving parity**: 1,000 saved test trips rebuilt from booking inputs | `tests/integration/test_quote_parity.py` | features identical; quotes within 1e-6 of Stage 08 |
| API: every status, 422 for bad input, API = service | `tests/integration/test_api.py` | 13 passed |
| Demo app, run headless | `tests/integration/test_streamlit_app.py` | 5 passed |
| Whole project | `pytest tests` | 257 passed |

Example: Times Square → JFK on a weekday at 17:30 quotes **$51.92**; the JFK-Manhattan flat fare in 2016 was $52.

## 5. Speed (Stage 01 target: under 100 ms per quote)

500 quotes, one at a time, through a real uvicorn server on 127.0.0.1 (after 20 warm-up quotes):

| Measure | p50 | p95 | p99 | Max |
|---------|----:|----:|----:|----:|
| End to end (HTTP) | 22.6 ms | 28.5 ms | 35.0 ms | 70.7 ms |
| Inside the service | 19.0 ms | 24.5 ms | 29.1 ms | 64.4 ms |

**Target met with room to spare:** even the slowest quote is under 100 ms. Start-up (model load)
takes about 5 s, once per server. Most of the time per quote is the DuckDB feature query; the
model itself is fast.

## 6. Decisions

| ID | Decision | Reason |
|----|----------|--------|
| DP-1 | Use the training feature SQL at serving time | One recipe, no skew (proven by the parity test) |
| DP-2 | Ranges from the validation week, per group | The test month must not tune anything |
| DP-3 | Refuse outside NYC; no quote over 20 miles or same place | Stage 08 limits; the model is unreliable there |
| DP-4 | Model loaded once at start-up | Quotes stay fast; health check shows when ready |
| DP-5 | Local only (127.0.0.1), no login | Portfolio demo; a public service needs more (section 7) |

## 7. Known limits

- **Straight-line distance**, not the driving route; road closures and live traffic are unknown.
- **Trained on 2015-2016 fares.** Today's fares are higher (fare changes since 2016); the model
  would need retraining on recent data before any real use. Stage 10 covers monitoring.
- **Tolls and tips** are not part of the quote (same as the training target).
- **No authentication, rate limiting or HTTPS.** Needed before exposing the API outside this computer.
- **One process.** Quotes are serialised by a lock on the DuckDB connection; for many users, run
  several workers.

## 8. Next: Stage 10 - Monitoring & Final Report

- What to watch in production: quote-vs-meter error by group, the share of `no_quote` and
  `refused`, input drift (distance and hour mix), latency.
- When to retrain.
- Final project report.
