"""Integration: the Stage 10 monitoring outputs agree with the plan and with Stage 08."""
import json

import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.monitoring.drift import LEVEL_ORDER, MONITOR_GROUPS, classify, decision

CFG = load_config()
M, E = CFG["monitoring"], CFG["evaluation"]
TABLES, FIGS = get_path(CFG, "tables"), get_path(CFG, "figures")
CHECKS = TABLES / M["tables"]["checks"]
pytestmark = pytest.mark.skipif(not CHECKS.exists(), reason="Stage 10 monitoring outputs not found")


@pytest.fixture(scope="module")
def checks():
    return pd.read_csv(CHECKS)


def _row(df, check, scope="all"):
    return df[(df.check == check) & (df.scope == scope)].iloc[0]


def test_every_planned_check_is_present_once(checks):
    expected = ([("input_psi", f) for f in M["input_drift"]["features"]]
                + [(c, "all") for c in ("mae_increase", "within_band_rate", "large_over_estimate_rate",
                                         "large_under_estimate_rate", "no_quote_share")]
                + [("group_within_band_drop", g) for g in MONITOR_GROUPS]
                + [("range_coverage", g) for g in ("normal", "LGA", "EWR")])
    assert sorted(zip(checks.check, checks.scope)) == sorted(expected)
    assert set(checks.level) <= set(LEVEL_ORDER)


def test_psi_levels_follow_the_plan(checks):
    d = M["input_drift"]
    for r in checks[checks.check == "input_psi"].itertuples():
        assert r.level == classify(r.value, d["psi_warning"], d["psi_alert"])


def test_reference_is_all_test_trips_and_equals_the_stage_08_result(checks):
    guard = json.loads((get_path(CFG, "models") / E["guard_file"]).read_text(encoding="utf-8"))
    for name in ("within_band_rate", "large_over_estimate_rate", "large_under_estimate_rate"):
        assert _row(checks, name).reference == pytest.approx(guard["metrics"][name], abs=1e-5)


def test_mae_change_equals_the_stage_08_drift_check(checks):
    drift = pd.read_csv(TABLES / E["tables"]["drift"]).set_index("role").loc["selected"]
    assert _row(checks, "mae_increase").value == pytest.approx(drift["mae_increase"], abs=1e-6)
    assert _row(checks, "within_band_rate").value == pytest.approx(drift["within_band_drift"], abs=1e-6)


def test_reference_range_coverage_is_close_to_the_designed_80_percent(checks):
    # ranges were built on the validation week; the unseen test month must land near 80%
    for r in checks[checks.check == "range_coverage"].itertuples():
        assert r.reference == pytest.approx(M["price_ranges"]["coverage_expected"], abs=0.03)


def test_input_shares_add_up_to_one(checks):
    s = pd.read_csv(TABLES / M["tables"]["input_shares"])
    assert set(s.feature) == set(M["input_drift"]["features"])
    sums = s.groupby("feature")[["share_reference", "share_current"]].sum()
    assert ((sums - 1).abs() < 1e-4).all().all()


def test_figures_exist():
    for num, name in M["figures"].items():
        path = FIGS / f"stage_10_{num}_{name}.png"
        assert path.exists() and path.stat().st_size > 10_000


@pytest.mark.skipif(not (get_path(CFG, "logs") / "stage_10_monitoring.log").exists(),
                    reason="Stage 10 log not found (logs are not in git)")
def test_logged_decision_matches_the_table(checks):
    log = (get_path(CFG, "logs") / "stage_10_monitoring.log").read_text(encoding="utf-8")
    assert f"DECISION            : {decision(checks.level, M)}" in log
