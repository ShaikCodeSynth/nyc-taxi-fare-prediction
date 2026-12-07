"""Unit tests for nyc_taxi_fare.features.build_features, on trips with known answers."""
import math
from datetime import datetime

import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.features.build_features import (
    EVALUATION_ONLY, TARGET, build_feature_file, feature_columns, feature_expressions,
    features_select_sql,
)
from trip_factory import trip

CFG = load_config()
FEATURES, AIRPORTS = CFG["features"], CFG["eda"]["airports"]
JFK_TERMINAL = {"pickup_latitude": 40.6413, "pickup_longitude": -73.7781}
TIMES_SQUARE = {"dropoff_latitude": 40.7580, "dropoff_longitude": -73.9855}


def _haversine_python(lat1, lon1, lat2, lon2, r=3958.8):
    """Independent reference implementation (plain Python, not the SQL under test)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@pytest.fixture
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def _features(con, trips):
    con.register("t", pd.DataFrame(trips))
    return con.execute(features_select_sql(FEATURES, AIRPORTS, "t")).df()


def test_output_columns_are_exactly_the_approved_features_plus_target(con):
    df = _features(con, [trip()])
    assert list(df.columns) == feature_columns(FEATURES) + [TARGET, "source_file", "pickup_date",
                                                            "VendorID", "trip_distance"]
    assert len(feature_columns(FEATURES)) == 14


def test_pickup_date_is_a_split_key_not_a_feature(con):
    r = _features(con, [trip(tpep_pickup_datetime=datetime(2016, 2, 29, 23, 59))]).iloc[0]
    assert pd.Timestamp(r["pickup_date"]).date().isoformat() == "2016-02-29"
    assert "pickup_date" not in feature_columns(FEATURES)


def test_evaluation_only_columns_are_copied_but_never_features(con):
    r = _features(con, [trip(VendorID=1, trip_distance=7.25)]).iloc[0]
    assert (int(r["VendorID"]), r["trip_distance"]) == (1, 7.25)
    assert not {"VendorID", "trip_distance"} & set(feature_columns(FEATURES))


def test_haversine_jfk_to_times_square(con):
    r = _features(con, [trip(**JFK_TERMINAL, **TIMES_SQUARE)]).iloc[0]
    expected = _haversine_python(40.6413, -73.7781, 40.7580, -73.9855)
    assert r["haversine_miles"] == pytest.approx(expected, rel=1e-9)
    assert 13 < r["haversine_miles"] < 14                     # about 13.5 miles in a straight line


def test_haversine_is_zero_for_the_same_point(con):
    same = {"dropoff_latitude": 40.75, "dropoff_longitude": -73.98}
    assert _features(con, [trip(**same)]).iloc[0]["haversine_miles"] == pytest.approx(0)


@pytest.mark.parametrize("when, dow, weekend", [
    (datetime(2016, 1, 15, 10, 0), 5, 0),       # Friday
    (datetime(2016, 1, 16, 10, 0), 6, 1),       # Saturday
    (datetime(2016, 1, 17, 23, 59), 7, 1),      # Sunday
    (datetime(2016, 1, 18, 0, 0), 1, 0),        # Monday
])
def test_time_features(con, when, dow, weekend):
    r = _features(con, [trip(tpep_pickup_datetime=when)]).iloc[0]
    assert (r["hour"], r["day_of_week"], r["is_weekend"]) == (when.hour, dow, weekend)


def test_jfk_pickup_sets_only_its_flag(con):
    r = _features(con, [trip(**JFK_TERMINAL)]).iloc[0]
    flags = {f: int(r[f]) for f in FEATURES["model_features"]["airports"]}
    assert flags == {f: int(f == "pickup_jfk") for f in flags}


def test_unknown_feature_in_config_is_an_error():
    bad = {"model_features": {"x": ["not_a_feature"]}}
    with pytest.raises(KeyError, match="not_a_feature"):
        features_select_sql(bad, AIRPORTS, "t")


def test_no_forbidden_or_cleaning_column_is_read(con):
    """No feature expression reads a cleaning/forbidden column; the only such columns in the
    whole SELECT are the approved evaluation-only ones (copied as is, never features)."""
    cols = CFG["business"]["columns"]
    blocked = cols["cleaning"] + cols["forbidden"] + ["passenger_count"]
    exprs = feature_expressions(AIRPORTS)
    feature_sql = " ".join(exprs[f] for f in feature_columns(FEATURES))
    for c in blocked:
        assert c not in feature_sql, c
    sql = features_select_sql(FEATURES, AIRPORTS, "t")
    assert {c for c in blocked if c in sql} == set(EVALUATION_ONLY) & set(blocked)


def test_build_feature_file_writes_all_rows(con, tmp_path):
    clean = tmp_path / "clean.parquet"
    con.register("t", pd.DataFrame([trip(), trip(fare_amount=20.0)]))
    con.execute(f"COPY t TO '{clean.as_posix()}' (FORMAT parquet)")
    out = tmp_path / "features.parquet"
    assert build_feature_file(con, clean, out, FEATURES, AIRPORTS) == 2
    assert out.exists() and not list(tmp_path.glob("*.tmp"))
