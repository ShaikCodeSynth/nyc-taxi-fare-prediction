"""Unit tests: monitoring checks (src/nyc_taxi_fare/monitoring/drift.py) and the monitoring plan."""
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.features.build_features import feature_columns
from nyc_taxi_fare.monitoring.drift import (
    ALERT, OK, WARNING, accuracy_checks, classify, decision, feature_psi, input_drift_checks,
    monitor_group, no_quote_share, operations_checks, psi, quantile_edges, range_coverage,
    range_group, shares,
)

CFG = load_config()
MON = CFG["monitoring"]
RNG = np.random.default_rng(42)


# ------------------------------------------------------------------ plan
def test_plan_is_approved_and_compares_with_the_test_month():
    assert MON["status"] == "approved"
    assert MON["reference"] == "test" and MON["example_month"] == "drift"
    assert set(CFG["evaluation"]["prediction_files"]) >= {MON["reference"], MON["example_month"]}
    assert MON["random_seed"] == CFG["modeling"]["random_seed"]


def test_limits_equal_the_stage_01_and_stage_09_settings():
    assert MON["accuracy"]["mae_increase_alert"] == \
        CFG["business"]["operational_targets"]["drift_mae_increase_max"]
    lo, hi = CFG["deployment"]["range_quantiles"]
    assert MON["price_ranges"]["coverage_expected"] == pytest.approx(hi - lo)
    assert MON["price_ranges"]["coverage_warning_min"] < MON["price_ranges"]["coverage_expected"]
    d = MON["input_drift"]
    assert 0 < d["psi_warning"] < d["psi_alert"]


def test_monitored_inputs_are_model_features_or_the_trip_group():
    assert set(MON["input_drift"]["features"]) <= set(feature_columns(CFG["features"])) | {"trip_group"}


# ------------------------------------------------------------------ levels
@pytest.mark.parametrize("value,expected", [(0.05, OK), (0.10, OK), (0.11, WARNING),
                                            (0.25, WARNING), (0.26, ALERT)])
def test_classify_higher_is_worse_limits_are_inclusive(value, expected):
    assert classify(value, 0.10, 0.25) == expected


@pytest.mark.parametrize("value,expected", [(0.85, OK), (0.80, OK), (0.79, ALERT)])
def test_classify_lower_is_worse(value, expected):
    assert classify(value, alert=0.80, higher_is_worse=False) == expected


def test_decision():
    assert decision([OK, OK], MON) == "no action"
    assert decision([OK, WARNING], MON).startswith("watch")
    assert decision([WARNING, ALERT], MON) == "retrain"


# ------------------------------------------------------------------ PSI
def test_psi_is_zero_for_identical_shares_and_positive_otherwise():
    s = pd.Series([0.2, 0.3, 0.5])
    assert psi(s, s) == 0
    assert psi(s, pd.Series([0.5, 0.3, 0.2])) > 0.25


def test_psi_handles_an_empty_bin():
    assert np.isfinite(psi(pd.Series([0.5, 0.5, 0.0]), pd.Series([0.4, 0.4, 0.2])))


def test_quantile_bins_split_the_reference_evenly():
    x = RNG.uniform(0, 10, 100_000)
    edges = quantile_edges(x, 10)
    assert len(edges) == 9
    np.testing.assert_allclose(shares(x, edges), 0.1, atol=1e-3)


def test_feature_psi_small_for_same_distribution_large_for_shift():
    a, b = RNG.exponential(2, 200_000), RNG.exponential(2, 200_000)
    spec = {"kind": "quantile", "bins": 10}
    assert feature_psi(pd.Series(a), pd.Series(b), spec, 1e-4) < 0.01
    assert feature_psi(pd.Series(a), pd.Series(a * 1.8), spec, 1e-4) > 0.25


def test_category_psi_counts_a_new_category():
    ref = pd.Series(["normal"] * 90 + ["JFK"] * 10)
    cur = pd.Series(["normal"] * 80 + ["JFK"] * 10 + ["EWR"] * 10)
    assert feature_psi(ref, cur, {"kind": "category"}, 1e-4) > 0.05


def test_input_drift_checks_return_one_row_per_feature():
    n = 5_000
    df = pd.DataFrame({"haversine_miles": RNG.exponential(2, n), "hour": RNG.integers(0, 24, n),
                       "day_of_week": RNG.integers(0, 7, n), "trip_group": "normal"})
    rows = input_drift_checks(df, df, MON)
    assert [r["scope"] for r in rows] == list(MON["input_drift"]["features"])
    assert all(r["level"] == OK and r["value"] == 0 for r in rows)


# ------------------------------------------------------------------ groups
def _flags(**on):
    cols = [f"{e}_{a}" for e in ("pickup", "dropoff") for a in ("jfk", "lga", "ewr")]
    return pd.DataFrame([{c: int(c in on) for c in cols}])


@pytest.mark.parametrize("flags,group,rgroup", [({}, "normal", "normal"),
                                                 ({"dropoff_jfk": 1}, "JFK", "normal"),
                                                 ({"pickup_lga": 1}, "LGA", "LGA"),
                                                 ({"pickup_jfk": 1, "dropoff_ewr": 1}, "EWR", "EWR")])
def test_monitor_and_range_groups(flags, group, rgroup):
    df = _flags(**flags)
    assert monitor_group(df).iloc[0] == group and range_group(df).iloc[0] == rgroup


# ------------------------------------------------------------------ accuracy
def _month(n, noise, seed):
    r = np.random.default_rng(seed)
    fare = r.uniform(5, 40, n)
    return pd.DataFrame({"fare_amount": fare, "pred_selected": fare + r.normal(0, noise, n),
                         "trip_group": "normal"})


def test_accuracy_checks_ok_for_the_same_month_alert_for_a_worse_one():
    ref = _month(20_000, 1.0, 1)
    same = {r["check"]: r["level"] for r in accuracy_checks(ref, ref, CFG)}
    assert set(same.values()) == {OK}
    worse = {r["check"]: r["level"] for r in accuracy_checks(ref, _month(20_000, 3.0, 2), CFG)}
    assert worse["mae_increase"] == ALERT and worse["within_band_rate"] == ALERT
    assert worse["group_within_band_drop"] == WARNING


# ------------------------------------------------------------------ ranges and operations
def test_range_coverage_by_hand():
    ranges = {"normal": {"low_offset": -1.0, "high_offset": 2.0}, "LGA": {"low_offset": -2.0, "high_offset": 5.0}}
    pred = [10, 10, 10, 10, 1.5]
    fare = [9.0, 12.0, 12.5, 7.0, 0.0]          # inside, inside (edge), above, below, low clipped at 0
    groups = ["normal", "normal", "normal", "LGA", "LGA"]
    cov = range_coverage(fare, pred, groups, ranges)
    assert cov["normal"] == pytest.approx(2 / 3) and cov["LGA"] == pytest.approx(1 / 2)


def test_no_quote_share_and_check():
    rules = CFG["deployment"]["rules"]
    assert no_quote_share([0.0, 1.0, 5.0, 25.0], rules) == 0.5
    ref = pd.DataFrame({"haversine_miles": [1.0] * 99 + [25.0]})
    cur = pd.DataFrame({"haversine_miles": [1.0] * 97 + [25.0] * 3})
    row = operations_checks(ref, cur, CFG)[0]
    assert row["value"] == pytest.approx(0.03) and row["level"] == WARNING
