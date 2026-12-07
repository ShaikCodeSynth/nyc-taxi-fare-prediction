"""Unit tests: the approved feature set (config.yaml, features) uses booking-time data only."""
from nyc_taxi_fare.config import load_config

CFG = load_config()
F = CFG["features"]
COLUMNS = CFG["business"]["columns"]


def test_feature_set_is_approved():
    assert F["status"] == "approved"


def test_raw_inputs_are_booking_time_feature_columns():
    assert set(F["raw_inputs"]) <= set(COLUMNS["feature"])


def test_no_cleaning_target_or_forbidden_column_is_a_model_feature():
    model = {f for group in F["model_features"].values() for f in group}
    blocked = set(COLUMNS["cleaning"]) | set(COLUMNS["target"]) | set(COLUMNS["forbidden"])
    assert not model & blocked


def test_dropped_features_are_not_used():
    model = {f for group in F["model_features"].values() for f in group}
    assert not model & set(F["dropped"])


def test_airport_flags_match_the_airport_boxes():
    flags = set(F["model_features"]["airports"])
    expected = {f"{d}_{a.lower()}" for d in ("pickup", "dropoff") for a in CFG["eda"]["airports"]}
    assert flags == expected
