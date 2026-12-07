    

"""Unit tests for modeling.lightgbm_model on small synthetic fares."""
import numpy as np
import pandas as pd
import pytest

from nyc_taxi_fare.modeling import lightgbm_model as lm
from nyc_taxi_fare.modeling.metrics import regression_metrics

PARAMS = {"learning_rate": 0.1, "num_leaves": 15, "min_child_samples": 5,
          "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1,
          "n_estimators": 2000, "early_stopping_rounds": 20}


def _fares(n, seed):
    """fare = 3 + 2.5 x miles, +40% at rush hour (8-9), plus small noise."""
    rng = np.random.default_rng(seed)
    x = pd.DataFrame({"haversine_miles": rng.uniform(0.2, 15, n).astype(np.float32),
                      "hour": rng.integers(0, 24, n).astype(np.int8)})
    rush = x["hour"].between(8, 9).to_numpy()
    y = (3 + 2.5 * x["haversine_miles"].to_numpy() * np.where(rush, 1.4, 1.0)
         + rng.normal(0, 0.3, n)).astype(np.float32)
    return x, y


@pytest.fixture(scope="module")
def data():
    return _fares(4000, 1), _fares(1000, 2)


@pytest.fixture(scope="module")
def trained(data):
    (xf, yf), (xv, yv) = data
    return lm.train_lightgbm(xf, yf, xv, yv, PARAMS, "regression_l1", seed=42)


def test_learns_better_than_the_mean(data, trained):
    _, (xv, yv) = data
    model_mae = regression_metrics(yv, lm.predict(trained.booster, xv))["mae"]
    mean_mae = regression_metrics(yv, np.full_like(yv, yv.mean()))["mae"]
    assert model_mae < 0.25 * mean_mae


def test_early_stopping_stops_before_the_limit(trained):
    assert 0 < trained.best_iteration < PARAMS["n_estimators"]
    assert trained.booster.current_iteration() <= trained.best_iteration + PARAMS["early_stopping_rounds"]


def test_best_val_mae_matches_predictions(data, trained):
    _, (xv, yv) = data
    mae = regression_metrics(yv, lm.predict(trained.booster, xv))["mae"]
    assert trained.best_val_mae == pytest.approx(mae, rel=1e-4)


def test_save_and_load_give_the_same_predictions(data, trained, tmp_path):
    _, (xv, _) = data
    loaded = lm.load_model(lm.save_model(trained.booster, tmp_path / "m" / "model.txt"))
    np.testing.assert_allclose(loaded.predict(xv), lm.predict(trained.booster, xv), rtol=1e-6)
    assert not (tmp_path / "m" / "model.txt.tmp").exists()


def test_same_seed_same_model(data):
    (xf, yf), (xv, yv) = data
    a = lm.train_lightgbm(xf, yf, xv, yv, PARAMS, "huber", seed=7)
    b = lm.train_lightgbm(xf, yf, xv, yv, PARAMS, "huber", seed=7)
    np.testing.assert_array_equal(lm.predict(a.booster, xv), lm.predict(b.booster, xv))


def test_config_params_are_not_changed(data):
    (xf, yf), (xv, yv) = data
    params = dict(PARAMS)
    lm.train_lightgbm(xf, yf, xv, yv, params, "regression")
    assert params == PARAMS


def test_progress_is_reported_every_n_trees(data):
    (xf, yf), (xv, yv) = data
    seen = []
    r = lm.train_lightgbm(xf, yf, xv, yv, PARAMS, "regression",
                          progress=lambda trees, mae: seen.append((trees, mae)), progress_every=10)
    trees = [t for t, _ in seen]
    assert trees == list(range(10, trees[-1] + 1, 10))          # every 10th tree, none skipped
    # training runs `patience` trees past the best one, then stops
    assert r.best_iteration <= trees[-1] + 10
    assert trees[-1] <= r.best_iteration + PARAMS["early_stopping_rounds"]
    assert all(mae > 0 for _, mae in seen)


def test_unknown_objective_and_mismatched_columns_raise(data):
    (xf, yf), (xv, yv) = data
    with pytest.raises(ValueError):
        lm.train_lightgbm(xf, yf, xv, yv, PARAMS, "poisson")
    with pytest.raises(ValueError):
        lm.train_lightgbm(xf, yf, xv[["hour", "haversine_miles"]], yv, PARAMS, "regression")
