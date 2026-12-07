"""The business section of config.yaml must match the Stage 01 decisions."""
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.validation.schema import (
    classified_columns, find_duplicate_classifications, find_leakage,
)


@pytest.fixture(scope="module")
def business() -> dict:
    return load_config()["business"]


def test_all_19_columns_classified_exactly_once(business):
    cols = business["columns"]
    assert len(classified_columns(cols)) == 19
    assert find_duplicate_classifications(cols) == []


def test_no_leakage_in_feature_columns(business):
    cols = business["columns"]
    assert find_leakage(cols["feature"], cols["forbidden"] + cols["target"]) == []


def test_target_column_is_in_target_class(business):
    assert business["target_column"] in business["columns"]["target"]


def test_kpi_rates_are_fractions(business):
    for key, value in business["kpi_targets"].items():
        if "rate" in key:
            assert 0 < value <= 1, key


def test_data_split_groups_do_not_overlap(business):
    split = business["data_split"]
    train, test, drift = (set(split[k]) for k in ("train_files", "test_files", "drift_files"))
    assert not (train & test)
    assert not (train & drift)
    assert not (test & drift)
