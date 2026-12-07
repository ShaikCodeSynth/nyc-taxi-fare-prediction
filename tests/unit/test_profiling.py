"""Unit tests for nyc_taxi_fare.analysis.profiling on a tiny table."""
from datetime import datetime

import duckdb
import pytest

from nyc_taxi_fare.analysis.profiling import (
    datetime_profile, numeric_profile, percentile_label, value_counts,
)
from trip_factory import make_trips_view, trip

FILE_A, FILE_B = "yellow_tripdata_2016-01.csv", "yellow_tripdata_2016-02.csv"


@pytest.fixture
def con():
    connection = duckdb.connect()
    make_trips_view(connection, [
        trip(fare_amount=10.0),
        trip(fare_amount=0.0),
        trip(fare_amount=-5.0),
        trip(fare_amount=None, payment_type=2),
        trip(fare_amount=20.0, source_file=FILE_B,
             tpep_pickup_datetime=datetime(2016, 1, 31, 23, 50)),   # January trip in Feb file
    ])
    yield connection
    connection.close()


def test_percentile_label():
    assert percentile_label(0.001) == "p0.1"
    assert percentile_label(0.5) == "p50"
    assert percentile_label(0.999) == "p99.9"


def test_numeric_profile_counts_missing_zeros_negatives(con):
    df = numeric_profile(con, "fare_amount", [0.5])
    a = df[df.scope == "ALL"].iloc[0]
    assert (a["rows"], a["missing"], a["zeros"], a["negatives"]) == (5, 1, 1, 1)
    assert a["min"] == -5.0 and a["max"] == 20.0
    assert list(df["scope"]) == [FILE_A, FILE_B, "ALL"]       # ALL comes last


def test_value_counts_percentages_add_up_per_scope(con):
    df = value_counts(con, "payment_type")
    for scope, group in df.groupby("scope"):
        assert group["pct"].sum() == pytest.approx(100.0), scope


def test_value_counts_labels_missing_values():
    con = duckdb.connect()
    make_trips_view(con, [trip(), trip(payment_type=None)])
    df = value_counts(con, "payment_type")
    assert "<missing>" in set(df["value"])
    con.close()


def test_datetime_profile_counts_trips_outside_file_month(con):
    df = datetime_profile(con, "tpep_pickup_datetime")
    by_scope = df.set_index("scope")["outside_file_month"]
    assert by_scope[FILE_A] == 0
    assert by_scope[FILE_B] == 1
    assert by_scope["ALL"] == 1
