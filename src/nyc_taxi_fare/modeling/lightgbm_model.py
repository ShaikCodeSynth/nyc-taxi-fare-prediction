"""LightGBM fare model (Stage 07): train with early stopping on the validation week.

Early stopping watches MAE ("l1") for every objective, because MAE is the
primary Stage 01 target - so the objectives are compared on the same yardstick.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import lightgbm as lgb
import numpy as np
import pandas as pd

OBJECTIVES = ("regression", "regression_l1", "huber")
STOP_METRIC = "l1"


@dataclass
class TrainResult:
    booster: lgb.Booster
    objective: str
    best_iteration: int
    best_val_mae: float
    seconds: float


def _lgb_params(params: dict, objective: str, seed: int) -> tuple[dict, int, int]:
    """Split config params into LightGBM params, number of rounds and patience."""
    p = dict(params)
    rounds = int(p.pop("n_estimators"))
    patience = int(p.pop("early_stopping_rounds"))
    p.update(objective=objective, metric=STOP_METRIC, seed=seed,
             deterministic=True, force_col_wise=True, verbose=-1)
    return p, rounds, patience


def _progress_callback(every: int, report: Callable[[int, float], None]):
    """Call report(trees, validation MAE) every `every` trees."""
    def callback(env) -> None:
        if (env.iteration + 1) % every == 0:
            report(env.iteration + 1, float(env.evaluation_result_list[0][2]))
    callback.order = 20                      # LightGBM runs callbacks by order; early stopping is 30
    return callback


def train_lightgbm(x_fit: pd.DataFrame, y_fit, x_val: pd.DataFrame, y_val,
                   params: dict, objective: str, seed: int = 42,
                   progress: Callable[[int, float], None] | None = None,
                   progress_every: int = 250) -> TrainResult:
    """Train one model; stops when validation MAE has not improved for `patience` rounds.

    progress: optional report(trees, validation MAE), called every `progress_every` trees.
    """
    if objective not in OBJECTIVES:
        raise ValueError(f"unknown objective {objective!r}; expected one of {OBJECTIVES}")
    if list(x_fit.columns) != list(x_val.columns):
        raise ValueError("fit and validation features differ")
    p, rounds, patience = _lgb_params(params, objective, seed)
    start = time.perf_counter()
    train_set = lgb.Dataset(x_fit, label=np.asarray(y_fit), free_raw_data=True)
    val_set = lgb.Dataset(x_val, label=np.asarray(y_val), reference=train_set)
    callbacks = [lgb.early_stopping(patience, verbose=False)]
    if progress is not None:
        callbacks.append(_progress_callback(progress_every, progress))
    booster = lgb.train(p, train_set, num_boost_round=rounds, valid_sets=[val_set],
                        valid_names=["validation"], callbacks=callbacks)
    return TrainResult(booster=booster, objective=objective,
                       best_iteration=int(booster.best_iteration),
                       best_val_mae=float(booster.best_score["validation"][STOP_METRIC]),
                       seconds=time.perf_counter() - start)


def predict(booster: lgb.Booster, x: pd.DataFrame) -> np.ndarray:
    """Predict with the best iteration found by early stopping."""
    return booster.predict(x, num_iteration=booster.best_iteration or None)


def save_model(booster: lgb.Booster, path: Path) -> Path:
    """LightGBM text format (readable, version-independent); keeps only the best trees."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    booster.save_model(str(tmp), num_iteration=booster.best_iteration or None)
    tmp.replace(path)
    return path


def load_model(path: Path) -> lgb.Booster:
    return lgb.Booster(model_file=str(path))
