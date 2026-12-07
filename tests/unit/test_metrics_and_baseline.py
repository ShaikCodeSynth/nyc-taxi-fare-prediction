"""Unit tests for modeling.metrics and modeling.baseline with hand-calculated answers."""
import math

import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.modeling.baseline import LinearBaseline
from nyc_taxi_fare.modeling.metrics import check_targets, regression_metrics

BUSINESS = load_config()["business"]

# actual 10, 10, 10, 10 ; predicted 10, 12, 4, 16 -> errors 0, +2, -6, +6
Y = [10.0, 10.0, 10.0, 10.0]
P = [10.0, 12.0, 4.0, 16.0]


def test_mae_rmse_median():
    m = regression_metrics(Y, P)
    assert m["mae"] == pytest.approx((0 + 2 + 6 + 6) / 4)              # 3.5
    assert m["rmse"] == pytest.approx(math.sqrt((0 + 4 + 36 + 36) / 4))   # sqrt(19)
    assert m["median_ae"] == pytest.approx(4.0)                       # median of 0, 2, 6, 6


def test_business_rates():
    m = regression_metrics(Y, P)
    assert m["within_band_rate"] == 0.5                  # |0| and |2| are within $2.50
    assert m["large_over_estimate_rate"] == 0.25         # +6
    assert m["large_under_estimate_rate"] == 0.25        # -6


def test_band_edge_is_inclusive():
    assert regression_metrics([10.0], [12.5])["within_band_rate"] == 1.0


def test_r2_perfect_and_mean_prediction():
    y = [1.0, 2.0, 3.0]
    assert regression_metrics(y, y)["r2"] == pytest.approx(1.0)
    assert regression_metrics(y, [2.0, 2.0, 2.0])["r2"] == pytest.approx(0.0)


def test_float32_inputs_give_the_same_result():
    a = regression_metrics(np.float32(Y), np.float32(P))
    assert a["mae"] == pytest.approx(3.5)


def test_bad_inputs_raise():
    with pytest.raises(ValueError):
        regression_metrics([1.0, 2.0], [1.0])
    with pytest.raises(ValueError):
        regression_metrics([], [])


def test_check_targets_uses_stage_01_limits():
    good = {"mae": 1.5, "rmse": 3.0, "median_ae": 1.0, "r2": 0.9, "within_band_rate": 0.85,
            "large_over_estimate_rate": 0.01, "large_under_estimate_rate": 0.01}
    assert all(check_targets(good, BUSINESS).values())
    assert not check_targets({**good, "mae": 2.01}, BUSINESS)["mae"]
    assert not check_targets({**good, "within_band_rate": 0.79}, BUSINESS)["within_band_rate"]


def test_baseline_recovers_an_exact_line(tmp_path):
    x = pd.DataFrame({"haversine_miles": [0.0, 1.0, 2.0, 5.0]})
    y = 2.5 + 3.0 * x["haversine_miles"]
    b = LinearBaseline("haversine_miles").fit(x, y)
    assert (b.intercept, b.slope, b.rows_fitted) == (pytest.approx(2.5), pytest.approx(3.0), 4)
    assert b.predict(pd.DataFrame({"haversine_miles": [10.0]}))[0] == pytest.approx(32.5)
    loaded = LinearBaseline.load(b.save(tmp_path / "baseline.json"))
    assert loaded == b


def test_baseline_without_variance_raises():
    with pytest.raises(ValueError):
        LinearBaseline("haversine_miles").fit(pd.DataFrame({"haversine_miles": [1.0, 1.0]}),
                                              [5.0, 6.0])
