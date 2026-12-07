"""Integration: the quote service computes exactly what Stage 08 evaluated (no training/serving skew).

1,000 saved test trips (fixed sample) are rebuilt from their booking inputs and re-quoted
through QuoteService with the real selected model. Features and model output must equal the
Stage 08 values. Only booking inputs are used: coordinates, date and hour (the features use
the hour, so the minute does not matter).
"""
import duckdb
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.analysis.eda import sample_rows
from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.features.build_features import feature_columns

CFG = load_config()
DEP, E = CFG["deployment"], CFG["evaluation"]
PRED = get_path(CFG, "predictions_data") / E["prediction_files"]["test"]
RANGES = get_path(CFG, "models") / DEP["ranges_file"]
FEATURES = feature_columns(CFG["features"])

pytestmark = pytest.mark.skipif(not (PRED.exists() and RANGES.exists()),
                                reason="Stage 08 predictions or Stage 09 quote ranges not found")


@pytest.fixture(scope="module")
def service():
    from nyc_taxi_fare.serving.quote import QuoteService
    return QuoteService(CFG)                       # loads the real selected model once


@pytest.fixture(scope="module")
def saved():
    con = duckdb.connect()
    con.execute(f"CREATE VIEW p AS SELECT * FROM read_parquet('{PRED.as_posix()}') "
                f"WHERE haversine_miles <= {DEP['rules']['max_straight_miles']}")
    df = sample_rows(con, "p", DEP["parity_sample_rows"], E["random_seed"],
                     FEATURES + ["pickup_date", "pred_selected"])
    con.close()
    df["tpep_pickup_datetime"] = pd.to_datetime(df["pickup_date"]) + pd.to_timedelta(df["hour"], unit="h")
    return df


def test_service_features_equal_the_saved_features(service, saved):
    built = service.build_features(saved)
    np.testing.assert_array_equal(built.to_numpy(), saved[FEATURES].to_numpy())


def test_service_quotes_equal_the_stage_08_predictions(service, saved):
    raw = service.predict_raw(saved)
    np.testing.assert_allclose(raw, saved["pred_selected"].to_numpy(), atol=1e-6)


def test_one_quote_equals_the_saved_prediction(service, saved):
    r = saved.iloc[0]
    q = service.quote(r.pickup_latitude, r.pickup_longitude, r.dropoff_latitude,
                      r.dropoff_longitude, r.tpep_pickup_datetime)
    if q.status in ("ok", "wide_range"):
        assert q.fare == pytest.approx(round(r.pred_selected, 2), abs=0.005)
        assert q.low <= q.fare <= q.high
