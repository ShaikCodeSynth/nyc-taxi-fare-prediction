"""Score a held-out month (test or drift) with the Stage 07 models.

- load_scoring_frame(): the 14 features, the fare and the segment-only columns of one month.
  Only the 14 features are ever passed to a model (model_input()).
- predict_in_chunks(): score in blocks with a progress report; same result as one pass.
- The "score once" guard: the test month may be scored only while the guard file is absent.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable

import duckdb
import numpy as np
import pandas as pd

from nyc_taxi_fare.analysis.eda import register_view, split_files
from nyc_taxi_fare.config import get_path
from nyc_taxi_fare.features.build_features import EVALUATION_ONLY, TARGET, feature_columns
from nyc_taxi_fare.modeling import lightgbm_model as lm
from nyc_taxi_fare.modeling.baseline import LinearBaseline

SPLITS = {"test": "test_files", "drift": "drift_files"}
EXTRA = ["pickup_date"] + EVALUATION_ONLY          # kept next to the predictions, never model input
PREDICTION_COLUMNS = {"selected": "pred_selected", "baseline": "pred_baseline"}


class GuardError(RuntimeError):
    """The test month was already scored."""


# ---------------------------------------------------------------- data
def load_scoring_frame(con: duckdb.DuckDBPyConnection, cfg: dict, split: str) -> pd.DataFrame:
    """Features + fare + segment-only columns of the test or drift month (compact types)."""
    if split not in SPLITS:
        raise ValueError(f"split must be one of {tuple(SPLITS)}, got {split!r}")
    features = feature_columns(cfg["features"])
    view = f"scoring_{split}"
    register_view(con, view, split_files(cfg, SPLITS[split], folder="features_data"))
    df = con.execute(f"SELECT {', '.join(features + [TARGET] + EXTRA)} FROM {view}").df()
    for c in features + [TARGET, "trip_distance"]:
        df[c] = df[c].astype(np.float32 if df[c].dtype.kind == "f" else np.int8)
    df["VendorID"] = df["VendorID"].astype(np.int8)
    return df


def model_input(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Exactly the 14 approved features, in training order - nothing else reaches a model."""
    return df[feature_columns(cfg["features"])]


# ---------------------------------------------------------------- models
def load_models(cfg: dict) -> dict[str, tuple[str, Callable[[pd.DataFrame], np.ndarray]]]:
    """{'selected': (name, predict), 'baseline': (name, predict)} from the Stage 07 files."""
    models = get_path(cfg, "models")
    sel = json.loads((models / "selected_model.json").read_text(encoding="utf-8"))
    root = models.parent
    if sel["objective"] == "ols":
        base = LinearBaseline.load(root / sel["file"])
        selected = (sel["model"], base.predict)
    else:
        booster = lm.load_model(root / sel["file"])
        selected = (sel["model"], booster.predict)
    baseline = LinearBaseline.load(models / "baseline_linear.json")
    return {"selected": selected, "baseline": ("baseline_linear", baseline.predict)}


def predict_in_chunks(predict: Callable[[pd.DataFrame], np.ndarray], x: pd.DataFrame,
                      chunk_rows: int = 1_000_000,
                      progress: Callable[[int, int], None] | None = None) -> np.ndarray:
    """Predict block by block; progress(rows_done, rows_total) after each block."""
    if chunk_rows < 1:
        raise ValueError("chunk_rows must be >= 1")
    out = np.empty(len(x), dtype=np.float64)
    for start in range(0, len(x), chunk_rows):
        end = min(start + chunk_rows, len(x))
        out[start:end] = predict(x.iloc[start:end])
        if progress is not None:
            progress(end, len(x))
    return out


# ---------------------------------------------------------------- guard
def guard_path(cfg: dict) -> Path:
    return get_path(cfg, "models") / cfg["evaluation"]["guard_file"]


def check_guard(path: Path) -> None:
    """Raise GuardError if the test month was already scored."""
    if Path(path).exists():
        raise GuardError(f"the test month was already scored ({Path(path).name} exists); "
                         "it is scored only once")


def write_guard(path: Path, record: dict) -> Path:
    """Write the guard record (tmp file, then rename); refuses to overwrite."""
    path = Path(path)
    check_guard(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({**record, "scored_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                              indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


# ---------------------------------------------------------------- output
def write_predictions(con: duckdb.DuckDBPyConnection, df: pd.DataFrame, out: Path,
                      compression: str = "zstd") -> int:
    """Write the scored frame as Parquet (tmp, then rename); return the row count."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    con.register("scored_df", df)
    try:
        con.execute(f"COPY scored_df TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION {compression})")
    finally:
        con.unregister("scored_df")
    n = con.execute(f"SELECT COUNT(*) FROM read_parquet('{tmp.as_posix()}')").fetchone()[0]
    if n != len(df):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{out.name}: wrote {n:,} rows for {len(df):,}")
    tmp.replace(out)
    return n
