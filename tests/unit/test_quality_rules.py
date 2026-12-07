"""Unit tests for nyc_taxi_fare.validation.quality_rules.

One good trip plus one trip per rule that breaks ONLY that rule:
each rule must flag exactly its own trip and nothing else.
"""
from datetime import datetime

import duckdb
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.validation.quality_rules import (
    any_violation_sql, build_rules, duplicate_counts, violation_counts,
)
from trip_factory import make_trips_view, trip

DQ = load_config()["data_quality"]

# rule id -> a trip that breaks only that rule
BAD_TRIPS = {
    "DQ-01": trip(pickup_latitude=0.0, pickup_longitude=0.0),              # GPS (0, 0)
    "DQ-02": trip(fare_amount=-3.0),
    "DQ-03": trip(passenger_count=0),
    "DQ-04": trip(tpep_dropoff_datetime=datetime(2016, 1, 15, 9, 0, 0)),   # before pickup
    "DQ-05": trip(trip_distance=0.0),
    "DQ-06": trip(payment_type=4),                                         # dispute
    "DQ-07": trip(tpep_pickup_datetime=datetime(2015, 12, 31, 23, 0),
                  tpep_dropoff_datetime=datetime(2015, 12, 31, 23, 20)),
    "DQ-09": trip(RatecodeID=5),                                           # negotiated
}


@pytest.fixture
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def _flags(con, rows):
    """For each row: the set of rule ids it breaks."""
    make_trips_view(con, rows)
    rules = build_rules(DQ)
    cols = ", ".join(f'{r.violation_sql} AS "{r.rule_id}"' for r in rules)
    df = con.execute(f"SELECT {cols} FROM trips").df()
    return [set(df.columns[df.iloc[i].astype(bool)]) for i in range(len(df))]


def test_good_trip_breaks_no_rule(con):
    assert _flags(con, [trip()]) == [set()]


@pytest.mark.parametrize("rule_id", sorted(BAD_TRIPS))
def test_each_rule_flags_only_its_own_bad_trip(con, rule_id):
    assert _flags(con, [BAD_TRIPS[rule_id]]) == [{rule_id}]


def test_missing_value_counts_as_violation(con):
    assert "DQ-02" in _flags(con, [trip(fare_amount=None)])[0]


def test_boundaries_are_inclusive(con):
    rows = [trip(fare_amount=DQ["fare_min"]), trip(fare_amount=DQ["fare_max"]),
            trip(passenger_count=DQ["passenger_max"])]
    assert _flags(con, rows) == [set(), set(), set()]


def test_any_counts_a_row_once_even_if_it_breaks_two_rules(con):
    make_trips_view(con, [trip(), trip(fare_amount=-1.0, trip_distance=0.0)])
    v = violation_counts(con, build_rules(DQ))
    a = v[v.scope == "ALL"].set_index("rule_id")["violations"]
    assert (a["DQ-02"], a["DQ-05"], a["ANY"]) == (1, 1, 1)


@pytest.mark.parametrize("code, broken", [(1, False), (2, False), (5, True), (99, True)])
def test_ratecode_rule_uses_an_allow_list(con, code, broken):
    """Known good codes pass; negotiated (5) and codes never seen before (99) break DQ-09."""
    assert ("DQ-09" in _flags(con, [trip(RatecodeID=code)])[0]) is broken


def test_rules_follow_config_thresholds():
    stricter = {**DQ, "fare_max": 50.0}
    sql = {r.rule_id: r.violation_sql for r in build_rules(stricter)}["DQ-02"]
    assert "50.0" in sql


def test_any_violation_sql_joins_all_rules():
    rules = build_rules(DQ)
    assert any_violation_sql(rules).count(" OR ") >= len(rules) - 1


def test_duplicate_counts_finds_extra_copies(con):
    make_trips_view(con, [trip(), trip(), trip(), trip(fare_amount=15.0)])
    d = duplicate_counts(con).set_index("scope")
    assert d.loc["ALL", "rows"] == 4
    assert d.loc["ALL", "duplicates"] == 2          # 3 identical rows = 2 extra copies
