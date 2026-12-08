# System Design

How the parts fit together: what runs offline, what runs per request, how a model moves from
training to serving, how the system fails, and what changes for production.
Decisions behind it: [Architecture Decision Records](adr/README.md).

## 1. Requirements

| Type | Requirement | Status today |
|---|---|---|
| Functional | Quote the meter fare of a NYC yellow-taxi trip from pickup, dropoff and time | Done |
| Functional | Return a price range, and refuse or warn where the model is weak | Done ([ADR-0006](adr/0006-refuse-rather-than-guess.md)) |
| Functional | Explain the model and report its test performance (`/model-info`) | Done |
| Latency | p95 < 100 ms per quote | 28.5 ms over HTTP (measured) |
| Correctness | Serving features identical to training features | Parity test, 1,000 trips within 1e-6 |
| Reproducibility | Same config + data → same model and numbers | Seeds and settings in `configs/config.yaml`; pinned versions |
| Integrity | The served model is exactly the evaluated one | SHA-256 check on download ([ADR-0008](adr/0008-model-as-verified-release-asset.md)) |
| Observability | Know when quality drops before riders complain | 16 monthly checks + retrain rule (Stage 10) |
| Security | Authentication, rate limits, HTTPS | **Not in the demo** - required for production (section 6) |

## 2. Architecture

```mermaid
flowchart TB
    subgraph OFF["Offline - batch, on a schedule"]
        RAW[("TLC trip CSVs")] --> ING["Ingest<br/>CSV → Parquet"]
        ING --> CLEAN["Clean<br/>9 quality rules"]
        CLEAN --> Q[("Quarantine<br/>+ rule broken")]
        CLEAN --> FEAT["Features<br/>shared DuckDB SQL"]
        FEAT --> TRAIN["Train + select<br/>validation week"]
        TRAIN --> EVAL["Evaluate once<br/>test month + guard file"]
        EVAL --> RANGES["Price ranges<br/>validation errors"]
        EVAL --> REL[("Release asset<br/>model.xz + SHA-256")]
    end

    subgraph ON["Online - per request"]
        APP["Booking app /<br/>Streamlit dashboard"] -->|"POST /quote"| API["FastAPI"]
        API --> SVC["QuoteService"]
        SVC --> RULES{"Business rules<br/>inside NYC? 0.01-20 mi?"}
        RULES -->|ok| F1["Features<br/>same SQL, 1 row"]
        F1 --> M["LightGBM<br/>in memory"]
        M --> R["Fare + range<br/>+ messages"]
        RULES -->|refused / no quote| R
    end

    subgraph MON["Monitoring - monthly"]
        LOGS[("Quotes + meter fares")] --> CHK["16 checks<br/>PSI, accuracy, coverage"]
        CHK -->|alert| TRAIN
    end

    REL -->|"download once, verify"| SVC
    RANGES --> SVC
    FEAT -.->|"same recipe"| F1
    R --> LOGS
```

## 3. Request path

1. The client sends pickup and dropoff coordinates and the pickup time to `POST /quote`.
   Pydantic validates types and ranges; a malformed request gets HTTP 422 and never reaches the model.
2. `QuoteService` applies the business rules: outside the NYC training area → `refused`;
   under 0.01 or over 20 straight-line miles → `no_quote`.
3. The features are built with the training SQL on a one-row table
   ([ADR-0007](adr/0007-one-feature-recipe-for-training-and-serving.md)).
4. LightGBM predicts the fare. The range is the quote plus the error offsets of the trip's group
   (normal, LaGuardia, Newark - [ADR-0005](adr/0005-price-range-from-validation-errors.md)).
5. The response holds `status`, `fare`, `low`, `high`, `group`, `messages`, `model` and
   `latency_ms`.

Time budget (measured, p50): 19.0 ms inside the service, 22.6 ms end to end over HTTP.

## 4. Model lifecycle

```mermaid
flowchart LR
    A["Train<br/>Stage 07"] --> B["Select<br/>selected_model.json"]
    B --> C["Score test month once<br/>test_evaluation.json"]
    C --> D["Publish release<br/>.xz + SHA-256"]
    D --> E["Pin in config<br/>reviewed change"]
    E --> F["Serve<br/>download + verify"]
    F --> G["Monitor monthly"]
    G -->|"alert"| A
```

- **Versioning:** one model = one GitHub release asset + its SHA-256 in `configs/config.yaml`.
  The JSON records in `models/` (selection, test result, ranges) are committed next to the code.
- **Promotion:** a new model only serves after it is scored once on a test month newer than its
  training data and its checksum is pinned in a reviewed config change.
- **Rollback:** pin the previous release asset and checksum; no retraining needed.

## 5. Failure modes

| Failure | What happens | Detected by |
|---|---|---|
| Model download fails or the file is changed | Start-up stops with `ModelDownloadError`; no wrong model is served | Start-up log; `/health` never reports `ok` |
| Start-up takes 8.6 s to load the model | The API accepts connections only after the model is loaded (FastAPI lifespan); any request without a loaded model gets HTTP 503 | Use `GET /health` (`ok`) as the readiness probe, so traffic waits for it |
| Malformed request | HTTP 422 with the field in error | Client |
| Trip outside NYC, same place, or over 20 miles | `refused` / `no_quote` with a message; the app shows "metered fare" | No-quote share, monitored monthly |
| Airport trip with weak accuracy | `wide_range` and a message | Group accuracy, monitored monthly |
| Fares change (new tariff) or travel patterns move | Quotes drift away from meter fares | Accuracy and PSI checks → alert → retrain |
| Price ranges stop covering ~80% of fares | Range becomes misleading | Coverage check (warning below 70%) |
| Training and serving features diverge | Every quote is off with no error raised | Parity test fails |

## 6. From demo to production

| Area | Demo today | Production |
|---|---|---|
| Hosting | Streamlit Community Cloud (dashboard); API run locally | Container image on a managed service, at least 2 replicas behind a load balancer |
| Access | Open | API keys or OAuth between the app and the service; HTTPS only; rate limit per client |
| Model storage | GitHub release asset + SHA-256 | Object storage or a model registry, same checksum rule |
| Quote log | Not stored | Every quote logged (request, response, model version) and joined to the meter fare after the ride |
| Monitoring | Run by a script on a past month | Scheduled monthly job; alerts to the on-call channel |
| Retraining | Run stage by stage by hand | Scheduled pipeline triggered by the retrain rule, same scripts |
| Data | 2015-2016 public trips | Current trips from the operator's own booking and meter systems |
| Load | 500 sequential quotes tested | Load test with parallel clients at 2-3x the busiest hour before launch |

Sizing and cost: [business_impact.md](business_impact.md#5-cost-to-run---measured-and-estimated).
Launch steps and rollback: [rollout_plan.md](rollout_plan.md).

## 7. Code map

| Folder | Responsibility |
|---|---|
| `src/nyc_taxi_fare/ingestion` | CSV → Parquet, row counts reconciled |
| `src/nyc_taxi_fare/validation`, `cleaning` | Schema, 9 quality rules, quarantine |
| `src/nyc_taxi_fare/analysis` | Profiling and EDA |
| `src/nyc_taxi_fare/features` | The shared feature SQL |
| `src/nyc_taxi_fare/modeling` | Baseline, LightGBM, metrics, data splits |
| `src/nyc_taxi_fare/evaluation` | Score-once scoring, error analysis, SHAP |
| `src/nyc_taxi_fare/serving` | `QuoteService`, business rules, model download and checksum |
| `src/nyc_taxi_fare/monitoring` | PSI, accuracy, coverage and no-quote checks, retrain decision |
| `app/` | FastAPI service and Streamlit dashboard |
| `scripts/` | One runner per stage |
| `configs/config.yaml` | Every setting, limit and decision, with its reason |
| `tests/` | 328 unit and integration tests, including checks that these documents match the results |
