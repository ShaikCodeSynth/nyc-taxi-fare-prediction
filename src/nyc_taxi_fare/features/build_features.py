"""Build the approved model features (config.yaml, features) with DuckDB.

Only the raw booking-time columns listed in features.raw_inputs are read.
Every feature has one SQL expression here; feature_columns() returns them in
the approved order, and an unknown or missing feature is an error, so nothing
outside the approved list can reach the model.
"""
from __future__ import annotations

from pathlib import Path

import duckdb

EARTH_RADIUS_MILES = 3958.8
TARGET = "fare_amount"
# Extra columns kept in the feature files. NONE of them is a model feature:
# modeling.data.load_part() never returns them (tested).
# split keys: month (train/test/drift) and day (fit/validation)
SPLIT_KEYS = ["source_file", "pickup_date"]
# evaluation only (Stage 08, approved 2026-12-07): error by vendor (D-6) and the
# straight-line vs meter check. trip_distance is known only AFTER the trip -> leakage
# if used as a feature, so it is kept for analysis only.
EVALUATION_ONLY = ["VendorID", "trip_distance"]
KEEP = SPLIT_KEYS + EVALUATION_ONLY
KEEP_SQL = {"source_file": "source_file",
            "pickup_date": "CAST(tpep_pickup_datetime AS DATE) AS pickup_date",
            "VendorID": "VendorID::TINYINT AS VendorID",
            "trip_distance": "trip_distance"}


def haversine_sql(lat1: str, lon1: str, lat2: str, lon2: str) -> str:
    """Great-circle distance in miles between two points (degrees)."""
    return (f"2 * {EARTH_RADIUS_MILES} * asin(sqrt("
            f"pow(sin(radians({lat2} - {lat1}) / 2), 2) + "
            f"cos(radians({lat1})) * cos(radians({lat2})) * "
            f"pow(sin(radians({lon2} - {lon1}) / 2), 2)))")


def _in_box(lat: str, lon: str, box: list[float]) -> str:
    lat_min, lat_max, lon_min, lon_max = box
    return (f"({lat} BETWEEN {lat_min} AND {lat_max} "
            f"AND {lon} BETWEEN {lon_min} AND {lon_max})::TINYINT")


def feature_expressions(airports: dict[str, list[float]]) -> dict[str, str]:
    """SQL expression for every feature this project knows how to build."""
    pickup = "tpep_pickup_datetime"
    exprs = {
        "pickup_longitude": "pickup_longitude",
        "pickup_latitude": "pickup_latitude",
        "dropoff_longitude": "dropoff_longitude",
        "dropoff_latitude": "dropoff_latitude",
        "haversine_miles": haversine_sql("pickup_latitude", "pickup_longitude",
                                         "dropoff_latitude", "dropoff_longitude"),
        "hour": f"hour({pickup})::TINYINT",
        "day_of_week": f"isodow({pickup})::TINYINT",            # 1 = Monday ... 7 = Sunday
        "is_weekend": f"(isodow({pickup}) >= 6)::TINYINT",
    }
    for name, box in airports.items():
        exprs[f"pickup_{name.lower()}"] = _in_box("pickup_latitude", "pickup_longitude", box)
        exprs[f"dropoff_{name.lower()}"] = _in_box("dropoff_latitude", "dropoff_longitude", box)
    return exprs


def feature_columns(features_cfg: dict) -> list[str]:
    """The approved model features, in config order."""
    return [f for group in features_cfg["model_features"].values() for f in group]


def feature_select_list(features_cfg: dict, airports: dict[str, list[float]]) -> list[str]:
    """The approved feature expressions, in order - the ONE recipe used by training
    (features_select_sql) and by the quote service (serving.quote)."""
    exprs = feature_expressions(airports)
    wanted = feature_columns(features_cfg)
    unknown = [f for f in wanted if f not in exprs]
    if unknown:
        raise KeyError(f"No SQL expression for approved feature(s): {unknown}")
    return [f"{exprs[f]} AS {f}" if exprs[f] != f else f for f in wanted]


def features_select_sql(features_cfg: dict, airports: dict[str, list[float]],
                        source_sql: str) -> str:
    """SELECT that turns cleaned trips into model rows: features, target, split keys."""
    cols = feature_select_list(features_cfg, airports)
    keys = [KEEP_SQL[k] for k in KEEP]
    return f"SELECT {', '.join(cols + [TARGET] + keys)} FROM {source_sql}"


def build_feature_file(con: duckdb.DuckDBPyConnection, clean_file: Path, out: Path,
                       features_cfg: dict, airports: dict[str, list[float]],
                       compression: str = "zstd") -> int:
    """Write the model-ready Parquet file for one month; return its row count.

    Written as .tmp and renamed only when the row count equals the input.
    """
    src = "read_parquet('" + Path(clean_file).as_posix().replace("'", "''") + "')"
    tmp = out.with_name(out.name + ".tmp")
    out.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"COPY ({features_select_sql(features_cfg, airports, src)}) "
                f"TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION {compression})")
    n_in = con.execute(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
    n_out = con.execute(f"SELECT COUNT(*) FROM read_parquet('{tmp.as_posix()}')").fetchone()[0]
    if n_in != n_out:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{clean_file.name}: {n_out:,} feature rows for {n_in:,} input rows")
    tmp.replace(out)
    return n_out
