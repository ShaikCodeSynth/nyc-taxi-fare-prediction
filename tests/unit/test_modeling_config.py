"""Unit tests: the modelling plan (config.yaml, modeling) never touches the test month."""
import re
from datetime import date

from nyc_taxi_fare.config import load_config

CFG = load_config()
M = CFG["modeling"]
SPLIT = CFG["business"]["data_split"]


def _months(files: list[str]) -> set[str]:
    return {re.search(r"(\d{4}-\d{2})", f).group(1) for f in files}


def _validation_dates() -> tuple[date, date]:
    v = M["validation"]
    return date.fromisoformat(v["start_date"]), date.fromisoformat(v["end_date"])


def test_validation_is_seven_days():
    start, end = _validation_dates()
    assert (end - start).days + 1 == 7


def test_validation_days_lie_inside_the_training_months():
    start, end = _validation_dates()
    train = _months(SPLIT["train_files"])
    assert start.strftime("%Y-%m") in train and end.strftime("%Y-%m") in train


def test_validation_never_overlaps_test_or_drift_months():
    start, end = _validation_dates()
    held_out = _months(SPLIT["test_files"] + SPLIT["drift_files"])
    assert not {start.strftime("%Y-%m"), end.strftime("%Y-%m")} & held_out


def test_validation_is_the_end_of_the_latest_training_month():
    _, end = _validation_dates()
    latest = max(_months(SPLIT["train_files"]))
    year, month = map(int, latest.split("-"))
    next_month = date(year + (month == 12), month % 12 + 1, 1)
    assert (next_month - end).days == 1                    # end_date is that month's last day


def test_baseline_uses_an_approved_feature():
    approved = {f for g in CFG["features"]["model_features"].values() for f in g}
    assert M["baseline"]["feature"] in approved


def test_metrics_cover_the_stage_01_targets():
    assert {"mae", "rmse", "median_ae", "r2", "within_band_rate"} <= set(M["metrics"])
