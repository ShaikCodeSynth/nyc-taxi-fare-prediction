"""Unit tests for nyc_taxi_fare.cleaning.apply_rules on tiny Parquet files."""
from datetime import timedelta

import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.cleaning.apply_rules import clean_file, failed_rules_sql
from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.validation.quality_rules import build_rules
from trip_factory import GOOD_TRIP, trip

RULES = build_rules(load_config()["data_quality"])


@pytest.fixture
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def _run(con, tmp_path, trips):
    """Write trips to an 'interim' Parquet file, clean it, return (result, clean df, quarantine df)."""
    interim = tmp_path / "interim.parquet"
    con.register("trips_df", pd.DataFrame(trips))
    con.execute(f"COPY (SELECT * FROM trips_df) TO '{interim.as_posix()}' (FORMAT parquet)")
    con.unregister("trips_df")
    result = clean_file(con, interim, tmp_path / "clean.parquet",
                        tmp_path / "quarantine.parquet", RULES)
    clean = con.execute(f"SELECT * FROM read_parquet('{result.clean_file.as_posix()}')").df()
    quar = con.execute(f"SELECT * FROM read_parquet('{result.quarantine_file.as_posix()}')").df()
    return result, clean, quar


def test_good_trip_is_clean_and_bad_trip_is_quarantined(con, tmp_path):
    r, clean, quar = _run(con, tmp_path, [trip(), trip(fare_amount=-3.0)])
    assert (r.clean_rows, r.quarantine_rows) == (1, 1)
    assert clean["fare_amount"].tolist() == [12.0]
    assert list(quar["failed_rules"].iloc[0]) == ["DQ-02"]


def test_row_breaking_two_rules_lists_both(con, tmp_path):
    _, _, quar = _run(con, tmp_path, [trip(fare_amount=-3.0, trip_distance=0.0)])
    assert list(quar["failed_rules"].iloc[0]) == ["DQ-02", "DQ-05"]


def test_duplicates_keep_one_copy_and_quarantine_the_rest(con, tmp_path):
    r, clean, quar = _run(con, tmp_path, [trip(), trip(), trip()])
    assert (r.clean_rows, r.quarantine_rows) == (1, 2)
    assert all(list(f) == ["DQ-08"] for f in quar["failed_rules"])
    assert r.rule_counts["DQ-08"] == 2


def test_rows_reconcile_and_no_tmp_file_is_left(con, tmp_path):
    trips = [trip(), trip(passenger_count=0), trip(RatecodeID=99), trip(fare_amount=15.0)]
    r, _, _ = _run(con, tmp_path, trips)
    assert r.reconciled and r.input_rows == 4
    assert (r.clean_rows, r.quarantine_rows) == (2, 2)
    assert not list(tmp_path.glob("*.tmp"))


def test_clean_file_has_original_columns_sorted_by_pickup(con, tmp_path):
    start = GOOD_TRIP["tpep_pickup_datetime"]
    trips = [trip(tpep_pickup_datetime=start + timedelta(minutes=m),
                  tpep_dropoff_datetime=start + timedelta(minutes=m + 15)) for m in (30, 10, 20)]
    _, clean, quar = _run(con, tmp_path, trips)
    assert list(clean.columns) == list(GOOD_TRIP)                 # no failed_rules column
    assert clean["tpep_pickup_datetime"].is_monotonic_increasing
    assert list(quar.columns) == list(GOOD_TRIP) + ["failed_rules"]


def test_failed_rules_sql_is_empty_list_for_a_good_row(con):
    con.register("t", pd.DataFrame([trip()]))
    con.execute("CREATE VIEW trips AS SELECT * FROM t")
    assert list(con.execute(f"SELECT {failed_rules_sql(RULES)} FROM trips").fetchone()[0]) == []


def test_rule_counts_cover_every_rule(con, tmp_path):
    r, _, _ = _run(con, tmp_path, [trip()])
    assert set(r.rule_counts) == {x.rule_id for x in RULES} | {"DQ-08"}
    assert sum(r.rule_counts.values()) == 0
