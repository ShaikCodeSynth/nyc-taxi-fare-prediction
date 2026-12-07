"""Unit tests for nyc_taxi_fare.evaluation.scoring on tiny feature files and small models."""
import copy
import json
from datetime import datetime

import duckdb
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.evaluation import scoring
from nyc_taxi_fare.features.build_features import TARGET, build_feature_file, feature_columns
from nyc_taxi_fare.modeling import lightgbm_model as lm
from nyc_taxi_fare.modeling.baseline import LinearBaseline
from trip_factory import trip

BASE = load_config()
FEATURES = feature_columns(BASE["features"])
MONTHS = {"yellow_tripdata_2016-03.csv": 300.0, "yellow_tripdata_2015-01.csv": 100.0}


@pytest.fixture
def setup(tmp_path):
    """One tiny test month and one tiny drift month; fare tells the month apart."""
    cfg = copy.deepcopy(BASE)
    cfg["paths"] = {**cfg["paths"], "features_data": str(tmp_path / "features"),
                    "models": str(tmp_path / "models")}
    con = duckdb.connect()
    for name, fare in MONTHS.items():
        rows = [trip(tpep_pickup_datetime=datetime(2016, 3, 1, h), VendorID=1 + h % 2,
                     trip_distance=1.0 + h, fare_amount=fare + h, source_file=name) for h in range(6)]
        con.register("t", pd.DataFrame(rows))
        clean = tmp_path / f"{name}.parquet"
        con.execute(f"COPY t TO '{clean.as_posix()}' (FORMAT parquet)")
        con.unregister("t")
        build_feature_file(con, clean, tmp_path / "features" / name.replace(".csv", ".parquet"),
                           cfg["features"], cfg["eda"]["airports"])
    yield con, cfg, tmp_path
    con.close()


def test_frame_has_features_fare_and_segment_columns(setup):
    con, cfg, _ = setup
    df = scoring.load_scoring_frame(con, cfg, "test")
    assert list(df.columns) == FEATURES + [TARGET, "pickup_date", "VendorID", "trip_distance"]
    assert len(df) == 6 and df["VendorID"].dtype == np.int8


def test_each_split_reads_only_its_own_month(setup):
    con, cfg, _ = setup
    assert scoring.load_scoring_frame(con, cfg, "test")[TARGET].min() >= 300
    assert scoring.load_scoring_frame(con, cfg, "drift")[TARGET].max() < 200
    with pytest.raises(ValueError):
        scoring.load_scoring_frame(con, cfg, "train")


def test_model_input_is_exactly_the_14_features(setup):
    con, cfg, _ = setup
    x = scoring.model_input(scoring.load_scoring_frame(con, cfg, "test"), cfg)
    assert list(x.columns) == FEATURES
    assert not {TARGET, "VendorID", "trip_distance", "pickup_date"} & set(x.columns)


def _small_booster():
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.uniform(0, 10, (500, len(FEATURES))).astype(np.float32), columns=FEATURES)
    y = 3 + 2.5 * x["haversine_miles"] + rng.normal(0, 0.2, 500)
    params = {"learning_rate": 0.2, "num_leaves": 7, "min_child_samples": 5,
              "n_estimators": 50, "early_stopping_rounds": 10}
    return lm.train_lightgbm(x, y, x, y, params, "regression").booster, x


def test_chunked_predictions_equal_one_pass():
    booster, x = _small_booster()
    seen = []
    chunked = scoring.predict_in_chunks(booster.predict, x, chunk_rows=64,
                                        progress=lambda d, t: seen.append((d, t)))
    np.testing.assert_array_equal(chunked, booster.predict(x))
    assert seen[-1] == (500, 500) and len(seen) == 8           # ceil(500 / 64)


def test_bad_chunk_size_raises():
    with pytest.raises(ValueError):
        scoring.predict_in_chunks(lambda x: x, pd.DataFrame({"a": [1]}), chunk_rows=0)


def test_guard_allows_once_then_blocks(tmp_path):
    g = tmp_path / "test_evaluation.json"
    scoring.check_guard(g)                                     # absent -> allowed
    scoring.write_guard(g, {"model": "m", "mae": 1.0})
    assert json.loads(g.read_text())["model"] == "m" and "scored_at" in json.loads(g.read_text())
    with pytest.raises(scoring.GuardError):
        scoring.check_guard(g)
    with pytest.raises(scoring.GuardError):
        scoring.write_guard(g, {"model": "again"})
    assert json.loads(g.read_text())["model"] == "m"           # first record untouched


def test_load_models_reads_the_selection_record(setup):
    _, cfg, tmp = setup
    models = tmp / "models"
    LinearBaseline("haversine_miles", intercept=4.0, slope=3.0, rows_fitted=1).save(
        models / "baseline_linear.json")
    booster, x = _small_booster()
    lm.save_model(booster, models / "lightgbm_regression.txt")
    (models / "selected_model.json").write_text(json.dumps(
        {"model": "lightgbm_regression", "objective": "regression",
         "file": "models/lightgbm_regression.txt"}))
    m = scoring.load_models(cfg)
    assert m["selected"][0] == "lightgbm_regression" and m["baseline"][0] == "baseline_linear"
    np.testing.assert_allclose(m["selected"][1](x), booster.predict(x), rtol=1e-6)
    assert m["baseline"][1](pd.DataFrame({"haversine_miles": [2.0]}))[0] == pytest.approx(10.0)


def test_write_predictions_round_trip(setup, tmp_path):
    con, cfg, _ = setup
    df = scoring.load_scoring_frame(con, cfg, "test")
    df["pred_selected"] = df[TARGET] + 1.0
    out = tmp_path / "pred" / "p.parquet"
    assert scoring.write_predictions(con, df, out) == 6
    back = con.execute(f"SELECT * FROM read_parquet('{out.as_posix()}')").df()
    assert list(back.columns) == list(df.columns) and not out.with_name("p.parquet.tmp").exists()
