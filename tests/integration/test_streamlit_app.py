"""Integration: the Streamlit app runs headless (streamlit.testing AppTest) with the real model."""
import json
from pathlib import Path

import pytest

from nyc_taxi_fare.config import get_path, load_config

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP = PROJECT_ROOT / "app" / "streamlit_app.py"
CFG = load_config()


def _selected_model_file():
    """The selected LightGBM file (too large for git: a fresh clone has only its JSON record)."""
    record = get_path(CFG, "models") / CFG["deployment"]["model_record"]
    if not record.exists():
        return record
    return get_path(CFG, "models").parent / json.loads(record.read_text(encoding="utf-8"))["file"]


NEEDED = [get_path(CFG, "models") / CFG["deployment"]["ranges_file"], _selected_model_file()]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in NEEDED),
                                reason="Stage 07/09 outputs not found (model file, quote ranges)")


@pytest.fixture
def at():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.run()
    assert not app.exception, app.exception
    return app


def _pick(at, pickup, dropoff):
    at.selectbox(key="Pickup_place").set_value(pickup)
    at.selectbox(key="Dropoff_place").set_value(dropoff)
    at.run()
    assert not at.exception, at.exception


def test_default_trip_is_the_jfk_flat_fare(at):
    fare = float(at.metric[0].value.strip("$").replace(",", ""))
    assert 47 <= fare <= 57 and at.subheader[1].value == "Quote"


def test_app_equals_the_service(at):
    from datetime import datetime
    from nyc_taxi_fare.serving.quote import QuoteService
    _pick(at, "Times Square", "Wall Street")
    q = QuoteService(CFG).quote(40.7580, -73.9855, 40.7069, -74.0113, datetime(2016, 3, 15, 17, 30))
    assert at.metric[0].value == f"${q.fare:,.2f}"


def test_laguardia_shows_a_warning(at):
    _pick(at, "Times Square", "LaGuardia Airport")
    assert at.subheader[1].value == "Quote - wider price range" and len(at.warning) == 1


def test_same_place_gets_no_quote(at):
    _pick(at, "Penn Station", "Penn Station")
    assert at.subheader[1].value == "No quote" and len(at.metric) == 0 and len(at.error) == 1


def test_custom_point_outside_nyc_is_refused(at):
    at.selectbox(key="Dropoff_place").set_value("Custom coordinates")
    at.run()
    at.number_input(key="Dropoff_lat").set_value(42.6526)      # Albany
    at.run()
    assert at.subheader[1].value == "Refused" and len(at.error) == 1
