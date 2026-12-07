"""Build data/sample/test_month_sample.csv - 2,000 real test-month trips with their quotes.

A fixed random sample (seed 42) of the Stage 08 test predictions (March 2016), small enough
for GitHub to show as a table. Only booking inputs, the meter fare and the two quotes.
Run from the project root (ds_env activated):
    python scripts/build_data_sample.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import duckdb  # noqa: E402

from nyc_taxi_fare.analysis.eda import sample_rows  # noqa: E402
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.monitoring.drift import monitor_group  # noqa: E402

ROWS, SEED = 2_000, 42
OUT = ROOT / "data" / "sample" / "test_month_sample.csv"
COLUMNS = ["pickup_date", "hour", "day_of_week", "pickup_latitude", "pickup_longitude",
           "dropoff_latitude", "dropoff_longitude", "haversine_miles", "pickup_jfk", "pickup_lga",
           "pickup_ewr", "dropoff_jfk", "dropoff_lga", "dropoff_ewr", "fare_amount",
           "pred_selected", "pred_baseline"]


def build() -> Path:
    cfg = load_config()
    path = get_path(cfg, "predictions_data") / cfg["evaluation"]["prediction_files"]["test"]
    con = duckdb.connect()
    con.execute(f"CREATE VIEW p AS SELECT * FROM read_parquet('{path.as_posix()}')")
    df = sample_rows(con, "p", ROWS, SEED, COLUMNS)
    con.close()
    df.insert(df.columns.get_loc("haversine_miles") + 1, "trip_group", monitor_group(df))
    df = df.drop(columns=[c for c in COLUMNS if c.startswith(("pickup_jfk", "pickup_lga", "pickup_ewr",
                                                                "dropoff_jfk", "dropoff_lga", "dropoff_ewr"))])
    df = df.rename(columns={"haversine_miles": "straight_miles", "fare_amount": "meter_fare",
                            "pred_selected": "quote_lightgbm", "pred_baseline": "quote_baseline"})
    df["quote_error"] = df["quote_lightgbm"] - df["meter_fare"]
    df = df.sort_values(["pickup_date", "hour"]).reset_index(drop=True)
    for c in ("pickup_latitude", "pickup_longitude", "dropoff_latitude", "dropoff_longitude"):
        df[c] = df[c].round(5)
    for c in ("straight_miles", "meter_fare", "quote_lightgbm", "quote_baseline", "quote_error"):
        df[c] = df[c].round(2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    return OUT


if __name__ == "__main__":
    out = build()
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")
