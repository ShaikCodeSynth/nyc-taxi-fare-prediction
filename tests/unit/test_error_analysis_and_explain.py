"""Unit tests for evaluation.error_analysis, evaluation.explain and evaluation_charts."""
import duckdb
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.evaluation import error_analysis as ea
from nyc_taxi_fare.evaluation import evaluation_charts as charts
from nyc_taxi_fare.evaluation import explain
from nyc_taxi_fare.features.build_features import feature_columns
from nyc_taxi_fare.modeling import lightgbm_model as lm

CFG = load_config()
FEATURES = feature_columns(CFG["features"])


def _row(**kw):
    base = {f: 0 for f in FEATURES}
    base.update(haversine_miles=2.0, hour=10, is_weekend=0, VendorID=2, trip_distance=2.5,
                fare_amount=10.0, pred_selected=10.0, pred_baseline=10.0)
    base.update(kw)
    return base


@pytest.fixture
def con():
    c = duckdb.connect()
    rows = [_row(pred_selected=12.0, pred_baseline=4.0),                         # +2 / -6
            _row(pred_selected=10.0, pred_baseline=16.0, VendorID=1),           # 0 / +6
            _row(haversine_miles=15.0, trip_distance=18.0, fare_amount=50.0,
                 pred_selected=44.0, pred_baseline=50.0, pickup_jfk=1),         # -6 / 0
            _row(haversine_miles=3.0, trip_distance=1.0, pred_selected=11.0,    # GPS noise
                 pred_baseline=10.0, hour=23, is_weekend=1)]
    c.register("p_df", pd.DataFrame(rows))
    c.execute("CREATE VIEW p AS SELECT * FROM p_df")
    yield c
    c.close()


def test_segment_metrics_are_hand_checked(con):
    seg = ea.all_segments(con, "p", CFG)
    v = seg[seg.segment == "vendor"].set_index("value")
    assert v.loc["vendor 1", "trips"] == 1 and v.loc["vendor 1", "over_baseline"] == 1.0
    v2 = v.loc["vendor 2"]                     # errors selected +2, -6, +1 ; baseline -6, 0, 0
    assert v2["mae_selected"] == pytest.approx(3.0)
    assert v2["bias_selected"] == pytest.approx(-1.0)
    assert v2["within_band_selected"] == pytest.approx(2 / 3)
    assert v2["under_selected"] == pytest.approx(1 / 3) and v2["under_baseline"] == pytest.approx(1 / 3)


def test_every_segment_covers_all_trips(con):
    seg = ea.all_segments(con, "p", CFG)
    assert set(seg.segment) == set(ea.segment_sql(CFG))
    assert (seg.groupby("segment")["trips"].sum() == 4).all()
    assert np.allclose(seg.groupby("segment")["trips_pct"].sum(), 100)


def test_airport_straight_meter_and_day_labels(con):
    seg = ea.all_segments(con, "p", CFG).set_index(["segment", "value"])
    assert seg.loc[("airport", "JFK"), "trips"] == 1 and seg.loc[("airport", "none"), "trips"] == 3
    assert seg.loc[("straight_vs_meter", "straight > meter"), "trips"] == 1   # 3.0 > 1.05 x 1.0
    assert seg.loc[("day_type", "weekend"), "trips"] == 1
    assert seg.loc[("hour", "23"), "trips"] == 1 and ("hour", "10") in seg.index


def test_error_quantiles_signed(con):
    q = ea.error_quantiles(con, "p", qs=(0.0, 1.0)).set_index(["model", "quantile"])["error_usd"]
    assert q[("selected", 0.0)] == -6 and q[("selected", 1.0)] == 2
    assert q[("baseline", 0.0)] == -6 and q[("baseline", 1.0)] == 6


@pytest.fixture(scope="module")
def booster_and_x():
    rng = np.random.default_rng(3)
    x = pd.DataFrame(rng.uniform(0, 5, (600, len(FEATURES))).astype(np.float32), columns=FEATURES)
    y = 3 + 2.5 * x["haversine_miles"] + 0.5 * x["hour"] + rng.normal(0, 0.1, 600)
    p = {"learning_rate": 0.2, "num_leaves": 7, "min_child_samples": 5,
         "n_estimators": 80, "early_stopping_rounds": 10}
    return lm.train_lightgbm(x, y, x, y, p, "regression").booster, x


def test_gain_importance_ranks_the_real_drivers(booster_and_x):
    gain = explain.gain_importance(booster_and_x[0])
    assert list(gain["feature"][:2]) == ["haversine_miles", "hour"]
    assert gain["gain_pct"].sum() == pytest.approx(100)


def test_shap_contributions_add_up_and_rank_the_drivers(booster_and_x):
    booster, x = booster_and_x
    summary, contrib, base = explain.contributions(booster, x)
    np.testing.assert_allclose(contrib.sum(axis=1) + base, booster.predict(x), atol=1e-6)
    assert summary["feature"].iloc[0] == "haversine_miles"
    assert summary["mean_abs_contribution_usd"].iloc[0] > 2          # moves quotes by dollars


def test_half_sample_stability(booster_and_x):
    booster, x = booster_and_x
    _, contrib, _ = explain.contributions(booster, x)
    stab = explain.half_sample_stability(contrib, FEATURES)
    assert stab["feature"].iloc[0] == "haversine_miles"
    assert stab.loc[0, "rank_a"] == stab.loc[0, "rank_b"] == 1
    assert (stab["diff_usd"] >= 0).all() and len(stab) == len(FEATURES)


def test_all_charts_render(con, booster_and_x, tmp_path):
    seg = ea.all_segments(con, "p", CFG)
    sample = con.execute("SELECT * FROM p").df()
    booster, x = booster_and_x
    shap, _, _ = explain.contributions(booster, x)
    drift = pd.DataFrame({"role": ["selected", "baseline"], "mae_test": [1.2, 2.1],
                          "mae_drift": [1.3, 2.2]})
    files = [charts.predicted_vs_actual(sample, tmp_path / "1.png"),
             charts.error_distribution(sample, 2.5, tmp_path / "2.png"),
             charts.error_by_distance(seg, tmp_path / "3.png"),
             charts.error_by_hour(seg, tmp_path / "4.png"),
             charts.error_by_group(seg, tmp_path / "5.png"),
             charts.feature_importance(explain.gain_importance(booster), shap, len(x), tmp_path / "6.png"),
             charts.drift_check(drift, 0.20, tmp_path / "7.png")]
    assert all(f.read_bytes()[:4] == b"\x89PNG" for f in files)
