"""Exploratory data analysis tables (Stage 05).

Each function answers one EDA question (config.yaml, eda.questions) with DuckDB
on the FULL data of a view and returns a small pandas table. Charts (Stage 05,
Step 3) only illustrate these tables.

Only the training months are explored; split_files() makes that explicit.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from nyc_taxi_fare.config import get_path

DURATION_MIN = "date_diff('second', tpep_pickup_datetime, tpep_dropoff_datetime) / 60.0"
FARE_PER_MILE = "fare_amount / trip_distance"
SPEED_MPH = f"trip_distance / ({DURATION_MIN} / 60.0)"
DISTANCE_BANDS = [0, 1, 2, 3, 5, 10, 20, 100]          # miles; Stage 04 keeps (0, 100]


# ---------------------------------------------------------------- data access
def split_files(cfg: dict, split: str, folder: str = "processed_data",
                suffix: str = "") -> list[Path]:
    """Parquet files of one data split: 'train_files', 'test_files' or 'drift_files'."""
    return [get_path(cfg, folder) / f"{Path(f).stem}{suffix}.parquet"
            for f in cfg["business"]["data_split"][split]]


def register_view(con: duckdb.DuckDBPyConnection, name: str, files: list[Path]) -> int:
    """Create view `name` over the Parquet files; return its row count."""
    paths = ", ".join("'" + Path(p).as_posix().replace("'", "''") + "'" for p in files)
    con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet([{paths}])")
    return con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]


def sample_rows(con: duckdb.DuckDBPyConnection, view: str, n: int, seed: int,
                columns: list[str]) -> pd.DataFrame:
    """Reproducible random sample of n rows (for charts only).

    DuckDB guarantees the same sample for the same seed only with one thread,
    so the thread count is set to 1 for the sample and restored afterwards.
    """
    threads = con.execute("SELECT current_setting('threads')").fetchone()[0]
    con.execute("SET threads = 1")
    try:
        cols = ", ".join(columns)
        return con.execute(f"SELECT {cols} FROM {view} "
                           f"USING SAMPLE reservoir({int(n)} ROWS) REPEATABLE ({int(seed)})").df()
    finally:
        con.execute(f"SET threads = {int(threads)}")


def _band_sql(column: str, bands: list[float]) -> str:
    """CASE expression giving labels like '01: 0-1' (the prefix keeps the sort order)."""
    parts = [f"WHEN {column} <= {hi} THEN '{i + 1:02d}: {lo:g}-{hi:g}'"
             for i, (lo, hi) in enumerate(zip(bands, bands[1:]))]
    return "CASE " + " ".join(parts) + f" ELSE '{len(bands):02d}: >{bands[-1]:g}' END"


# ---------------------------------------------------------------- Q1
def fare_by_distance(con, view: str, bands: list[float] = DISTANCE_BANDS) -> pd.DataFrame:
    """Q1: fare per distance band (median, p10, p90) and median fare per mile."""
    return con.execute(f"""
        SELECT {_band_sql('trip_distance', bands)} AS distance_band,
               COUNT(*) AS trips,
               ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 3) AS trips_pct,
               quantile_cont(fare_amount, 0.10) AS fare_p10,
               median(fare_amount) AS fare_median,
               quantile_cont(fare_amount, 0.90) AS fare_p90,
               median({FARE_PER_MILE}) AS fare_per_mile_median,
               median({DURATION_MIN}) AS duration_min_median
        FROM {view} GROUP BY 1 ORDER BY 1
    """).df()


def fare_correlations(con, view: str) -> pd.DataFrame:
    """Q1: Pearson correlation of fare with distance and with duration (one row)."""
    return con.execute(f"""
        SELECT COUNT(*) AS trips,
               corr(fare_amount, trip_distance) AS corr_fare_distance,
               corr(fare_amount, {DURATION_MIN}) AS corr_fare_duration,
               regr_slope(fare_amount, trip_distance) AS usd_per_mile_slope,
               regr_intercept(fare_amount, trip_distance) AS usd_intercept
        FROM {view}
    """).df()


# ---------------------------------------------------------------- Q2
def fare_by_time(con, view: str) -> pd.DataFrame:
    """Q2: per weekday (1 = Monday) x hour: trips, median fare, fare per mile, speed."""
    return con.execute(f"""
        SELECT isodow(tpep_pickup_datetime) AS weekday,
               hour(tpep_pickup_datetime) AS hour,
               COUNT(*) AS trips,
               median(fare_amount) AS fare_median,
               median({FARE_PER_MILE}) AS fare_per_mile_median,
               median({SPEED_MPH}) AS speed_mph_median
        FROM {view} GROUP BY 1, 2 ORDER BY 1, 2
    """).df()


# ---------------------------------------------------------------- Q3
def _airport_sql(lat: str, lon: str, airports: dict[str, list[float]]) -> str:
    parts = [f"WHEN {lat} BETWEEN {a} AND {b} AND {lon} BETWEEN {c} AND {d} THEN '{name}'"
             for name, (a, b, c, d) in airports.items()]
    return "CASE " + " ".join(parts) + " ELSE 'none' END"


def airport_trips(con, view: str, airports: dict[str, list[float]]) -> pd.DataFrame:
    """Q3: trips starting / ending at each airport vs all other trips.

    Shows count, share, median fare and distance, and how many use the JFK flat
    rate (RatecodeID 2) or cost exactly $52.
    """
    pick = _airport_sql("pickup_latitude", "pickup_longitude", airports)
    drop = _airport_sql("dropoff_latitude", "dropoff_longitude", airports)
    stats = """COUNT(*) AS trips,
               ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM {v}), 3) AS trips_pct,
               median(fare_amount) AS fare_median,
               median(trip_distance) AS distance_median,
               ROUND(AVG((RatecodeID = 2)::INT) * 100, 2) AS ratecode_jfk_pct,
               ROUND(AVG((fare_amount = 52)::INT) * 100, 2) AS fare_52_pct""".format(v=view)
    return con.execute(f"""
        SELECT * FROM (
            SELECT 'pickup' AS direction, {pick} AS airport, {stats} FROM {view} GROUP BY 2
            UNION ALL
            SELECT 'dropoff' AS direction, {drop} AS airport, {stats} FROM {view} GROUP BY 2
        ) ORDER BY direction DESC, airport = 'none', airport
    """).df()


# ---------------------------------------------------------------- Q4
def fare_by_passengers(con, view: str) -> pd.DataFrame:
    """Q4: per passenger_count: trips, share, median fare, fare per mile, distance."""
    return con.execute(f"""
        SELECT passenger_count,
               COUNT(*) AS trips,
               ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 3) AS trips_pct,
               median(fare_amount) AS fare_median,
               median({FARE_PER_MILE}) AS fare_per_mile_median,
               median(trip_distance) AS distance_median
        FROM {view} GROUP BY 1 ORDER BY 1
    """).df()


# ---------------------------------------------------------------- Q5
def drift_compare(con, view: str) -> pd.DataFrame:
    """Q5: one row per source file with the key distributions side by side."""
    return con.execute(f"""
        SELECT source_file,
               COUNT(*) AS trips,
               AVG(fare_amount) AS fare_mean,
               median(fare_amount) AS fare_median,
               median(trip_distance) AS distance_median,
               median({DURATION_MIN}) AS duration_min_median,
               median({FARE_PER_MILE}) AS fare_per_mile_median,
               median({SPEED_MPH}) AS speed_mph_median,
               AVG(passenger_count) AS passengers_mean
        FROM {view} GROUP BY 1 ORDER BY 1
    """).df()


# ---------------------------------------------------------------- Q6
def quarantine_by_group(con, clean_view: str, quarantine_view: str,
                        group_sql: str, group_name: str) -> pd.DataFrame:
    """Q6: per group (e.g. pickup hour, VendorID): share of rows quarantined,
    and share removed for GPS (DQ-01) specifically."""
    return con.execute(f"""
        WITH clean AS (
            SELECT {group_sql} AS g, COUNT(*) AS n FROM {clean_view} GROUP BY 1
        ), quar AS (
            SELECT {group_sql} AS g, COUNT(*) AS n,
                   COUNT(*) FILTER (WHERE list_contains(failed_rules, 'DQ-01')) AS gps
            FROM {quarantine_view} GROUP BY 1
        )
        SELECT COALESCE(c.g, q.g) AS {group_name},
               COALESCE(c.n, 0) + COALESCE(q.n, 0) AS rows,
               COALESCE(q.n, 0) AS quarantined,
               ROUND(COALESCE(q.n, 0) * 100.0 / (COALESCE(c.n, 0) + COALESCE(q.n, 0)), 3)
                   AS quarantine_pct,
               ROUND(COALESCE(q.gps, 0) * 100.0 / (COALESCE(c.n, 0) + COALESCE(q.n, 0)), 3)
                   AS gps_removed_pct
        FROM clean c FULL OUTER JOIN quar q ON c.g = q.g
        ORDER BY 1
    """).df()
