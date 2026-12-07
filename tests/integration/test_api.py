"""Integration: the FastAPI quote service with the real model (FastAPI TestClient, no server)."""
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402

CFG = load_config()


def _selected_model_file():
    """The selected LightGBM file (too large for git: a fresh clone has only its JSON record)."""
    record = get_path(CFG, "models") / CFG["deployment"]["model_record"]
    if not record.exists():
        return record
    return get_path(CFG, "models").parent / json.loads(record.read_text(encoding="utf-8"))["file"]


NEEDED = [get_path(CFG, "models") / CFG["deployment"]["ranges_file"],
          get_path(CFG, "models") / CFG["evaluation"]["guard_file"], _selected_model_file()]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in NEEDED),
                                reason="Stage 07-09 outputs not found (model file, test result, ranges)")

TIMES_SQUARE = {"pickup_latitude": 40.7580, "pickup_longitude": -73.9855}
WHEN = "2016-03-15T17:30:00"


def _req(dlat, dlon, **kw):
    return {**TIMES_SQUARE, "dropoff_latitude": dlat, "dropoff_longitude": dlon,
            "pickup_datetime": WHEN, **kw}


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from app.api import app
    with TestClient(app) as c:                     # runs the start-up: loads the model once
        yield c


def test_health(client):
    r = client.get("/health").json()
    assert r["status"] == "ok" and r["model"] == "lightgbm_huber"


def test_normal_quote(client):
    r = client.post("/quote", json=_req(40.7128, -74.0060))
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok" and body["currency"] == "USD"
    assert body["low"] < body["fare"] < body["high"] and body["group"] == "normal"


def test_jfk_quote_is_close_to_the_flat_fare(client):
    body = client.post("/quote", json=_req(40.6413, -73.7781)).json()
    assert body["status"] == "ok" and 47 <= body["fare"] <= 57


@pytest.mark.parametrize("dest,status", [((40.7730, -73.8720), "wide_range"),      # LaGuardia
                                         ((40.6900, -74.1700), "wide_range"),      # Newark
                                         ((42.6526, -73.7562), "refused"),         # Albany
                                         ((40.7580, -73.9855), "no_quote")])       # same place
def test_every_status(client, dest, status):
    body = client.post("/quote", json=_req(*dest)).json()
    assert body["status"] == status and (body["fare"] is None) == (status in ("refused", "no_quote"))
    if status != "ok":
        assert body["messages"]


@pytest.mark.parametrize("bad", [{"pickup_latitude": "north"}, {"pickup_datetime": "soon"},
                                 {"dropoff_latitude": 123.0}])
def test_bad_input_is_a_422(client, bad):
    assert client.post("/quote", json={**_req(40.7128, -74.0060), **bad}).status_code == 422


def test_missing_field_is_a_422(client):
    req = _req(40.7128, -74.0060)
    del req["pickup_datetime"]
    assert client.post("/quote", json=req).status_code == 422


def test_api_equals_the_service(client):
    from app.api import STATE
    body = client.post("/quote", json=_req(40.7128, -74.0060)).json()
    q = STATE["service"].quote(40.7580, -73.9855, 40.7128, -74.0060, WHEN)
    assert (body["fare"], body["low"], body["high"]) == (q.fare, q.low, q.high)


def test_model_info(client):
    info = client.get("/model-info").json()
    assert info["model"] == "lightgbm_huber" and len(info["features"]) == 14
    assert info["test_month"]["targets_met"] == 7 and info["latency_target_ms"] == 100
    assert set(info["price_ranges"]) == {"normal", "LGA", "EWR"}
