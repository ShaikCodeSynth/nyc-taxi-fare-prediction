"""Unit tests for serving.quote with a stand-in model (fare = 3 + 2.5 x straight-line miles)."""
from datetime import datetime

import duckdb
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.features.build_features import features_select_sql, feature_columns
from nyc_taxi_fare.serving.quote import QuoteService, trip_group
from trip_factory import trip

CFG = load_config()
RANGES = {"normal": {"low_offset": -1.0, "high_offset": 2.0},
          "LGA": {"low_offset": -2.0, "high_offset": 5.0},
          "EWR": {"low_offset": -4.0, "high_offset": 7.5}}
WHEN = datetime(2016, 3, 15, 9, 30)
MIDTOWN = (40.7580, -73.9855)            # Times Square
DOWNTOWN = (40.7128, -74.0060)
LGA = (40.7730, -73.8720)
EWR = (40.6900, -74.1700)
JFK = (40.6413, -73.7781)


@pytest.fixture(scope="module")
def svc():
    return QuoteService(CFG, predict=lambda x: 3 + 2.5 * x["haversine_miles"].to_numpy(np.float64),
                        ranges=RANGES, model_name="stand-in")


def test_normal_trip_gets_a_quote_and_range(svc):
    q = svc.quote(*MIDTOWN, *DOWNTOWN, WHEN)
    assert q.status == "ok" and q.group == "normal" and q.messages == []
    assert q.fare == pytest.approx(3 + 2.5 * q.straight_miles, abs=0.02)
    assert (q.low, q.high) == (pytest.approx(q.fare - 1.0, abs=0.01), pytest.approx(q.fare + 2.0, abs=0.01))
    assert q.model == "stand-in" and q.latency_ms >= 0


def test_jfk_is_a_normal_quote(svc):
    assert svc.quote(*JFK, *MIDTOWN, WHEN).status == "ok"


@pytest.mark.parametrize("point,group,width", [(LGA, "LGA", 7.0), (EWR, "EWR", 11.5)])
def test_laguardia_and_newark_get_a_wider_range_and_a_warning(svc, point, group, width):
    q = svc.quote(*point, *MIDTOWN, WHEN)
    assert q.status == "wide_range" and q.group == group and len(q.messages) == 1
    assert q.high - q.low == pytest.approx(width, abs=0.02)


def test_outside_new_york_is_refused(svc):
    q = svc.quote(40.4400, -79.9959, *MIDTOWN, WHEN)          # Pittsburgh
    assert q.status == "refused" and q.fare is None and "pickup" in q.messages[0]
    q = svc.quote(*MIDTOWN, 42.6526, -73.7562, WHEN)          # Albany
    assert q.status == "refused" and "dropoff" in q.messages[0]


def test_over_20_miles_gets_no_automatic_quote(svc):
    q = svc.quote(40.52, -74.25, 40.98, -73.72, WHEN)          # Staten Island -> Bronx edge
    assert q.straight_miles > 20 and q.status == "no_quote" and q.fare is None


def test_same_place_gets_no_quote(svc):
    q = svc.quote(*MIDTOWN, *MIDTOWN, WHEN)
    assert q.status == "no_quote" and q.fare is None


@pytest.mark.parametrize("bad", [("x", -73.98, 40.7, -74.0, WHEN), (40.75, -73.98, 40.7, -74.0, "not a time"),
                                 (40.75, -73.98, None, -74.0, WHEN), (40.75, -73.98, 40.7, -74.0, None)])
def test_bad_input_is_refused_not_crashed(svc, bad):
    q = svc.quote(*bad)
    assert q.status == "refused" and q.fare is None


def test_low_bound_never_below_zero():
    s = QuoteService(CFG, predict=lambda x: np.zeros(len(x)), ranges=RANGES, model_name="zero")
    assert s.quote(*MIDTOWN, *DOWNTOWN, WHEN).low == 0.0


def test_time_string_and_datetime_give_the_same_quote(svc):
    a = svc.quote(*MIDTOWN, *DOWNTOWN, WHEN)
    b = svc.quote(*MIDTOWN, *DOWNTOWN, "2016-03-15T09:30:00")
    assert (a.fare, a.low, a.high) == (b.fare, b.low, b.high)


def test_service_features_equal_the_training_features(svc):
    """Same SQL recipe: the service and the Stage 06 builder give identical features."""
    trips = [trip(tpep_pickup_datetime=datetime(2016, 3, d, h), pickup_latitude=p[0],
                  pickup_longitude=p[1], dropoff_latitude=MIDTOWN[0], dropoff_longitude=MIDTOWN[1])
             for d, h, p in [(1, 0, JFK), (6, 8, LGA), (12, 17, EWR), (20, 23, DOWNTOWN)]]
    df = pd.DataFrame(trips)
    con = duckdb.connect()
    con.register("t", df)
    train = con.execute(features_select_sql(CFG["features"], CFG["eda"]["airports"], "t")).df()
    con.close()
    feats = feature_columns(CFG["features"])
    served = svc.build_features(df)
    np.testing.assert_allclose(served[feats].to_numpy(np.float64),
                               train[feats].to_numpy(np.float64), rtol=1e-6)


def test_trip_group_prefers_newark():
    f = pd.DataFrame({"pickup_ewr": [1, 0, 0], "dropoff_ewr": [0, 0, 0],
                      "pickup_lga": [0, 1, 0], "dropoff_lga": [1, 0, 0]})
    assert trip_group(f).tolist() == ["EWR", "LGA", "normal"]


def test_missing_trip_field_is_an_error(svc):
    with pytest.raises(ValueError):
        svc.build_features(pd.DataFrame({"pickup_latitude": [40.7]}))
