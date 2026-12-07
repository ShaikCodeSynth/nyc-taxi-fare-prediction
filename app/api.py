"""Fare quote API (Stage 09).

Endpoints
    POST /quote       pickup + dropoff coordinates and pickup time -> upfront quote
    GET  /health      is the model loaded?
    GET  /model-info  model, test results (Stage 08), rules and price-range groups

The model is loaded once at start-up (QuoteService). Every quote uses the same feature
SQL as training (tested: tests/integration/test_quote_parity.py).

Run from the project root (ds_env activated):
    uvicorn app.api:app --host 127.0.0.1 --port 8000
Then open http://127.0.0.1:8000/docs for the interactive documentation.
"""
from __future__ import annotations

import json
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.serving.quote import QuoteService  # noqa: E402

STATE: dict = {}


class QuoteRequest(BaseModel):
    pickup_latitude: float = Field(..., ge=-90, le=90, examples=[40.7580])
    pickup_longitude: float = Field(..., ge=-180, le=180, examples=[-73.9855])
    dropoff_latitude: float = Field(..., ge=-90, le=90, examples=[40.6413])
    dropoff_longitude: float = Field(..., ge=-180, le=180, examples=[-73.7781])
    pickup_datetime: datetime = Field(..., examples=["2016-03-15T17:30:00"],
                                      description="Local New York time of the pickup")


class QuoteResponse(BaseModel):
    status: str = Field(..., description="ok | wide_range | no_quote | refused")
    fare: float | None = None
    low: float | None = None
    high: float | None = None
    currency: str = "USD"
    group: str | None = None
    straight_miles: float | None = None
    messages: list[str] = []
    model: str | None = None
    latency_ms: float | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = load_config()
    STATE["cfg"] = cfg
    STATE["service"] = QuoteService(cfg)
    STATE["started_at"] = datetime.now().isoformat(timespec="seconds")
    yield
    STATE.clear()


app = FastAPI(title="NYC Taxi Upfront Fare API", version="1.0.0", lifespan=lifespan,
              description="Upfront fare quotes for New York yellow-taxi trips (portfolio project).")


def _service() -> QuoteService:
    if "service" not in STATE:
        raise HTTPException(status_code=503, detail="model not loaded")
    return STATE["service"]


@app.post("/quote", response_model=QuoteResponse)
def quote(req: QuoteRequest) -> QuoteResponse:
    q = _service().quote(req.pickup_latitude, req.pickup_longitude, req.dropoff_latitude,
                         req.dropoff_longitude, req.pickup_datetime)
    return QuoteResponse(**q.to_dict())


@app.get("/health")
def health() -> dict:
    svc = STATE.get("service")
    return {"status": "ok" if svc else "loading", "model": svc.model_name if svc else None,
            "started_at": STATE.get("started_at")}


@app.get("/model-info")
def model_info() -> dict:
    svc, cfg = _service(), STATE["cfg"]
    models = get_path(cfg, "models")
    test = json.loads((models / cfg["evaluation"]["guard_file"]).read_text(encoding="utf-8"))
    return {"model": svc.model_name,
            "features": svc.features,
            "test_month": {"files": test["test_files"], "trips": test["rows"],
                           "metrics": test["metrics"], "targets_met": test["targets_met"],
                           "gain_over_baseline": test["gain_over_baseline"]},
            "rules": cfg["deployment"]["rules"],
            "service_area": cfg["data_quality"]["nyc_bounds"],
            "price_ranges": svc.ranges,
            "latency_target_ms": cfg["deployment"]["latency_ms_max"]}
