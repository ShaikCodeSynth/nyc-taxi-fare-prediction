"""Error analysis on saved predictions (Stage 08): where is the model right or wrong?

Every number is computed by DuckDB on ALL scored trips of a predictions file.
error = prediction - fare (positive = over-quote), as in modeling.metrics.
"""
from __future__ import annotations

import duckdb
import pandas as pd

from nyc_taxi_fare.analysis.eda import _band_sql

MODELS = {"selected": "pred_selected", "baseline": "pred_baseline"}


def segment_sql(cfg: dict) -> dict[str, str]:
    """SQL label expression for each segment in config.yaml (evaluation.segments)."""
    s, e = cfg["evaluation"]["segments"], cfg["evaluation"]
    airports = [a.split("_", 1)[1].upper() for a in s["airport"] if a.startswith("pickup_")]
    airport_case = " ".join(f"WHEN pickup_{a.lower()} = 1 OR dropoff_{a.lower()} = 1 THEN '{a}'"
                            for a in airports)
    return {
        "distance_band": _band_sql("haversine_miles", s["distance_band"]),
        "hour": f"{s['hour']}",
        "day_type": f"CASE WHEN {s['day_type']} = 1 THEN 'weekend' ELSE 'weekday' END",
        "airport": f"CASE {airport_case} ELSE 'none' END",
        "vendor": f"'vendor ' || {s['vendor']}",
        "straight_vs_meter": (f"CASE WHEN haversine_miles > {float(e['straight_vs_meter_ratio_max'])} "
                              "* trip_distance THEN 'straight > meter' ELSE 'normal' END"),
    }


def _model_columns(band: float, large: float) -> str:
    parts = []
    for m, col in MODELS.items():
        err = f"({col} - fare_amount)"
        parts += [f"AVG(abs{err}) AS mae_{m}",
                  f"median(abs{err}) AS median_ae_{m}",
                  f"AVG({err}) AS bias_{m}",
                  f"AVG((abs{err} <= {band})::DOUBLE) AS within_band_{m}",
                  f"AVG(({err} > {large})::DOUBLE) AS over_{m}",
                  f"AVG(({err} < -{large})::DOUBLE) AS under_{m}"]
    return ",\n               ".join(parts)


def segment_errors(con: duckdb.DuckDBPyConnection, view: str, segment: str, label_sql: str,
                   band: float = 2.50, large: float = 5.00) -> pd.DataFrame:
    """Errors of both models per value of one segment (all trips)."""
    return con.execute(f"""
        SELECT '{segment}' AS segment, CAST({label_sql} AS VARCHAR) AS value,
               COUNT(*) AS trips,
               COUNT(*) * 100.0 / SUM(COUNT(*)) OVER () AS trips_pct,
               AVG(fare_amount) AS fare_mean,
               {_model_columns(band, large)}
        FROM {view} GROUP BY 2 ORDER BY 2""").df()


def all_segments(con: duckdb.DuckDBPyConnection, view: str, cfg: dict) -> pd.DataFrame:
    """One long table: every segment of the config, both models."""
    k = cfg["business"]["kpi_targets"]
    frames = [segment_errors(con, view, name, sql, k["accuracy_band_usd"], k["large_error_usd"])
              for name, sql in segment_sql(cfg).items()]
    out = pd.concat(frames, ignore_index=True)
    hour = out.segment == "hour"                       # numeric sort for hours
    out.loc[hour, "value"] = out.loc[hour, "value"].astype(int).map("{:02d}".format)
    return out.sort_values(["segment", "value"], kind="stable").reset_index(drop=True)


def error_quantiles(con: duckdb.DuckDBPyConnection, view: str,
                    qs: tuple[float, ...] = (0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99)) -> pd.DataFrame:
    """Signed error quantiles per model (negative = under-quote)."""
    rows = []
    for m, col in MODELS.items():
        vals = con.execute("SELECT " + ", ".join(
            f"quantile_cont({col} - fare_amount, {q})" for q in qs) + f" FROM {view}").fetchone()
        rows += [{"model": m, "quantile": q, "error_usd": v} for q, v in zip(qs, vals)]
    return pd.DataFrame(rows)
