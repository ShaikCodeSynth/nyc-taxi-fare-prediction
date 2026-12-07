"""Unit tests for nyc_taxi_fare.analysis.eda on tiny tables with known answers."""
import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.analysis import eda
from nyc_taxi_fare.config import load_config
from trip_factory import trip

CFG = load_config()
JFK = {"pickup_latitude": 40.645, "pickup_longitude": -73.78}         # inside the JFK box


@pytest.fixture
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def _view(con, name, trips):
    con.register(f"{name}_df", pd.DataFrame(trips))
    con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM {name}_df")


def test_eda_uses_only_training_files():
    names = {p.name for p in eda.split_files(CFG, "train_files")}
    split = CFG["business"]["data_split"]
    held_out = {f.replace(".csv", ".parquet") for f in split["test_files"] + split["drift_files"]}
    assert names and not names & held_out
    assert all(p.parent.name == "processed" for p in eda.split_files(CFG, "train_files"))


def test_quarantine_split_files_use_the_suffix():
    files = eda.split_files(CFG, "train_files", "quarantine_data", "_quarantine")
    assert all(p.name.endswith("_quarantine.parquet") and p.parent.name == "quarantine"
               for p in files)


def test_fare_by_distance_puts_trips_in_the_right_band(con):
    _view(con, "t", [trip(trip_distance=0.5), trip(trip_distance=2.5), trip(trip_distance=2.9)])
    df = eda.fare_by_distance(con, "t").set_index("distance_band")
    assert df.loc["01: 0-1", "trips"] == 1
    assert df.loc["03: 2-3", "trips"] == 2
    assert df["trips_pct"].sum() == pytest.approx(100, abs=0.01)


def test_fare_correlations_perfect_line(con):
    _view(con, "t", [trip(trip_distance=d, fare_amount=2.5 + 3 * d) for d in (1.0, 2.0, 4.0)])
    r = eda.fare_correlations(con, "t").iloc[0]
    assert r["corr_fare_distance"] == pytest.approx(1.0)
    assert r["usd_per_mile_slope"] == pytest.approx(3.0)
    assert r["usd_intercept"] == pytest.approx(2.5)


def test_fare_by_time_uses_iso_weekday_and_hour(con):
    _view(con, "t", [trip()])                     # 2016-01-15 10:00 was a Friday
    r = eda.fare_by_time(con, "t").iloc[0]
    assert (r["weekday"], r["hour"], r["trips"]) == (5, 10, 1)
    assert r["speed_mph_median"] == pytest.approx(2.5 / 0.25)     # 2.5 miles in 15 minutes


def test_airport_trips_detects_jfk_pickup(con):
    _view(con, "t", [trip(**JFK, fare_amount=52.0, RatecodeID=2), trip()])
    df = eda.airport_trips(con, "t", CFG["eda"]["airports"])
    jfk = df[(df.direction == "pickup") & (df.airport == "JFK")].iloc[0]
    assert (jfk["trips"], jfk["fare_52_pct"], jfk["ratecode_jfk_pct"]) == (1, 100.0, 100.0)
    none = df[(df.direction == "dropoff") & (df.airport == "none")].iloc[0]
    assert none["trips"] == 2


def test_fare_by_passengers_counts_each_group(con):
    _view(con, "t", [trip(passenger_count=1), trip(passenger_count=1), trip(passenger_count=3)])
    df = eda.fare_by_passengers(con, "t").set_index("passenger_count")
    assert df.loc[1, "trips"] == 2 and df.loc[3, "trips"] == 1


def test_drift_compare_has_one_row_per_file(con):
    _view(con, "t", [trip(source_file="a.csv"), trip(source_file="b.csv", fare_amount=20.0)])
    df = eda.drift_compare(con, "t").set_index("source_file")
    assert list(df.index) == ["a.csv", "b.csv"]
    assert df.loc["b.csv", "fare_median"] == 20.0


def test_sample_is_reproducible_and_restores_threads(con):
    _view(con, "t", [trip(fare_amount=float(i)) for i in range(1, 501)])
    con.execute("SET threads = 4")
    a = eda.sample_rows(con, "t", 50, 42, ["fare_amount"])
    b = eda.sample_rows(con, "t", 50, 42, ["fare_amount"])
    assert len(a) == 50 and a["fare_amount"].tolist() == b["fare_amount"].tolist()
    assert con.execute("SELECT current_setting('threads')").fetchone()[0] == 4


def test_quarantine_by_group_shares(con):
    _view(con, "c", [trip(), trip(), trip()])
    _view(con, "q", [{**trip(), "failed_rules": ["DQ-01"]}])
    r = eda.quarantine_by_group(con, "c", "q", "hour(tpep_pickup_datetime)", "hour").iloc[0]
    assert (r["hour"], r["rows"], r["quarantined"]) == (10, 4, 1)
    assert r["quarantine_pct"] == 25.0 and r["gps_removed_pct"] == 25.0
