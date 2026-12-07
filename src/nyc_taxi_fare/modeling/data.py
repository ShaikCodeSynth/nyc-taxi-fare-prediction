"""Load model data: X = the 14 approved features, y = fare_amount.

Parts (config.yaml, modeling.validation):
  fit         training months, pickup_date BEFORE the validation start
  validation  training months, pickup_date from start_date to end_date
  sample      a reproducible random sample of 'fit' for fast tuning
  test        the test month - only for the final model in Stage 08

The split keys (source_file, pickup_date) are used in SQL and never returned,
so a model cannot see them.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from nyc_taxi_fare.analysis.eda import register_view, split_files
from nyc_taxi_fare.features.build_features import TARGET, feature_columns

PARTS = ("fit", "validation", "sample", "test")


def _where(cfg: dict, part: str) -> str:
    v = cfg["modeling"]["validation"]
    if part in ("fit", "sample"):
        return f"pickup_date < DATE '{v['start_date']}'"
    if part == "validation":
        return f"pickup_date BETWEEN DATE '{v['start_date']}' AND DATE '{v['end_date']}'"
    return "TRUE"                                            # test: the whole test month


def source_files(cfg: dict, part: str) -> list:
    """Feature files a part may read: the training months, or the test month for 'test'."""
    split = "test_files" if part == "test" else "train_files"
    return split_files(cfg, split, folder="features_data")


def load_part(con: duckdb.DuckDBPyConnection, cfg: dict, part: str) -> tuple[pd.DataFrame, pd.Series]:
    """Return (X, y) for one part, with compact types (float32 / int8)."""
    if part not in PARTS:
        raise ValueError(f"part must be one of {PARTS}, got {part!r}")
    features = feature_columns(cfg["features"])
    view = f"model_{part}"
    register_view(con, f"{view}_all", source_files(cfg, part))
    con.execute(f"CREATE OR REPLACE VIEW {view} AS "
                f"SELECT {', '.join(features)}, {TARGET} FROM {view}_all WHERE {_where(cfg, part)}")

    if part == "sample":
        threads = con.execute("SELECT current_setting('threads')").fetchone()[0]
        con.execute("SET threads = 1")               # same seed -> same sample needs 1 thread
        try:
            m = cfg["modeling"]
            df = con.execute(f"SELECT * FROM {view} USING SAMPLE "
                             f"reservoir({int(m['tuning_sample_rows'])} ROWS) "
                             f"REPEATABLE ({int(m['random_seed'])})").df()
        finally:
            con.execute(f"SET threads = {int(threads)}")
    else:
        df = con.execute(f"SELECT * FROM {view}").df()

    y = df.pop(TARGET).astype(np.float32)
    for c in df.columns:
        df[c] = df[c].astype(np.float32 if df[c].dtype.kind == "f" else np.int8)
    return df[features], y
