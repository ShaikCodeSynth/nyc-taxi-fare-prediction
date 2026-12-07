"""Integration: the Streamlit dashboard runs headless (streamlit.testing AppTest) with the real model."""
import json
from datetime import datetime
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


NEEDED = [get_path(CFG, "models") / CFG["deployment"]["ranges_file"], _selected_model_file(),
          get_path(CFG, "models") / CFG["evaluation"]["guard_file"]]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in NEEDED),
                                reason="Stage 07-09 outputs not found (model file, test result, quote ranges)")


@pytest.fixture
def at():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(APP), default_timeout=180)
    app.run()
    assert not app.exception, app.exception
    return app


def _pick(at, pickup, dropoff):
    at.selectbox(key="Pickup_place").set_value(pickup)
    at.selectbox(key="Dropoff_place").set_value(dropoff)
    at.run()
    assert not at.exception, at.exception


def _metric(at, label):
    found = [m for m in at.metric if m.label == label]
    return found[0].value if found else None


def test_default_trip_is_the_jfk_flat_fare(at):
    fare = float(_metric(at, "Upfront fare").strip("$").replace(",", ""))
    assert 47 <= fare <= 57 and len(at.success) == 1 and not at.warning and not at.error


def test_app_equals_the_service(at):
    from nyc_taxi_fare.serving.quote import QuoteService
    _pick(at, "Times Square", "Wall Street")
    q = QuoteService(CFG).quote(40.7580, -73.9855, 40.7069, -74.0113, datetime(2016, 3, 15, 17, 30))
    assert _metric(at, "Upfront fare") == f"${q.fare:,.2f}"


def test_laguardia_shows_a_warning(at):
    _pick(at, "Times Square", "LaGuardia Airport")
    assert len(at.warning) == 1 and _metric(at, "Upfront fare") is not None


def test_same_place_gets_no_quote(at):
    _pick(at, "Penn Station", "Penn Station")
    assert len(at.error) == 1 and _metric(at, "Upfront fare") is None


def test_custom_point_outside_nyc_is_refused(at):
    at.selectbox(key="Dropoff_place").set_value("Custom coordinates")
    at.run()
    at.number_input(key="Dropoff_lat").set_value(42.6526)      # Albany
    at.run()
    assert len(at.error) == 1 and "outside" in at.error[0].value and _metric(at, "Upfront fare") is None


def test_hour_chart_headline_and_performance_tab(at):
    assert any("The same trip costs" in m.value for m in at.markdown)
    assert _metric(at, "Targets met") == "7 / 7"
    assert len(at.tabs) == 4
