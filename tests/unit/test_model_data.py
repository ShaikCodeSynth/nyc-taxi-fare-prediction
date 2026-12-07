"""Unit tests for nyc_taxi_fare.modeling.data on tiny feature files with known dates."""
import copy
from datetime import datetime

import duckdb
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.features.build_features import KEEP, build_feature_file, feature_columns
from nyc_taxi_fare.modeling import data
from trip_factory import trip

BASE = load_config()
# fare encodes the pickup day, so each row can be traced after loading
DAYS = [(1, 5), (2, 10), (2, 22), (2, 23), (2, 29)]        # (month, day) in 2016


@pytest.fixture
def setup(tmp_path):
    """Two tiny training months and one test month, written as real feature files."""
    cfg = copy.deepcopy(BASE)
    cfg["paths"] = {**cfg["paths"], "features_data": str(tmp_path / "features")}
    cfg["modeling"] = {**cfg["modeling"], "tuning_sample_rows": 2}
    con = duckdb.connect()
    months = {"yellow_tripdata_2016-01.csv": [d for d in DAYS if d[0] == 1],
              "yellow_tripdata_2016-02.csv": [d for d in DAYS if d[0] == 2],
              "yellow_tripdata_2016-03.csv": [(3, 1)]}
    for name, days in months.items():
        rows = [trip(tpep_pickup_datetime=datetime(2016, m, d, 10),
                     tpep_dropoff_datetime=datetime(2016, m, d, 10, 15),
                     fare_amount=float(m * 100 + d), source_file=name) for m, d in days]
        con.register("t", pd.DataFrame(rows))
        clean = tmp_path / f"{name}.clean.parquet"
        con.execute(f"COPY t TO '{clean.as_posix()}' (FORMAT parquet)")
        con.unregister("t")
        out = tmp_path / "features" / name.replace(".csv", ".parquet")
        build_feature_file(con, clean, out, cfg["features"], cfg["eda"]["airports"])
    yield con, cfg
    con.close()


def test_fit_is_before_validation_start(setup):
    con, cfg = setup
    _, y = data.load_part(con, cfg, "fit")
    assert sorted(y.tolist()) == [105.0, 210.0, 222.0]


def test_validation_is_only_feb_23_to_29(setup):
    con, cfg = setup
    _, y = data.load_part(con, cfg, "validation")
    assert sorted(y.tolist()) == [223.0, 229.0]


def test_fit_and_validation_do_not_overlap_and_cover_training(setup):
    con, cfg = setup
    fit = set(data.load_part(con, cfg, "fit")[1])
    val = set(data.load_part(con, cfg, "validation")[1])
    assert not fit & val and len(fit | val) == len(DAYS)


def test_test_month_is_never_in_training_parts(setup):
    con, cfg = setup
    for part in ("fit", "validation", "sample"):
        assert 301.0 not in set(data.load_part(con, cfg, part)[1]), part
    assert data.load_part(con, cfg, "test")[1].tolist() == [301.0]


@pytest.mark.parametrize("part", data.PARTS)
def test_x_has_exactly_the_14_features_and_no_kept_columns(setup, part):
    """Split keys, evaluation-only columns (VendorID, trip_distance) and the target never reach X."""
    con, cfg = setup
    x, _ = data.load_part(con, cfg, part)
    assert list(x.columns) == feature_columns(cfg["features"])
    assert not (set(KEEP) | {"fare_amount"}) & set(x.columns)
    assert {"VendorID", "trip_distance"} <= set(KEEP)


def test_compact_types(setup):
    con, cfg = setup
    x, y = data.load_part(con, cfg, "fit")
    assert x["haversine_miles"].dtype == np.float32 and x["hour"].dtype == np.int8
    assert y.dtype == np.float32


def test_sample_is_reproducible_and_from_fit_only(setup):
    con, cfg = setup
    a = data.load_part(con, cfg, "sample")[1].tolist()
    b = data.load_part(con, cfg, "sample")[1].tolist()
    assert a == b and len(a) == 2 and set(a) <= {105.0, 210.0, 222.0}


def test_unknown_part_is_an_error(setup):
    con, cfg = setup
    with pytest.raises(ValueError):
        data.load_part(con, cfg, "march")
