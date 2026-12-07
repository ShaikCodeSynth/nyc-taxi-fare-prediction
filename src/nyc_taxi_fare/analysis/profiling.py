"""Column profiling with DuckDB (Stage 03). Reads data, never changes it.

Every function returns a pandas DataFrame with a 'scope' column:
one row per source file plus an 'ALL' row for the whole dataset.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

VIEW = "trips"


def _q(name: str) -> str:
    """Quote an SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def percentile_label(p: float) -> str:
    """0.001 -> 'p0.1', 0.5 -> 'p50', 0.999 -> 'p99.9'."""
    return f"p{p * 100:g}"


def register_trips(con: duckdb.DuckDBPyConnection, parquet_files: list[Path]) -> int:
    """Create the view 'trips' over all Parquet files; return its row count.

    A view stores no data; queries read the Parquet files directly.
    """
    files = ", ".join("'" + Path(p).as_posix().replace("'", "''") + "'" for p in parquet_files)
    con.execute(f"CREATE OR REPLACE VIEW {VIEW} AS SELECT * FROM read_parquet([{files}])")
    return con.execute(f"SELECT COUNT(*) FROM {VIEW}").fetchone()[0]


def _scope_order(df: pd.DataFrame) -> pd.DataFrame:
    """Files in name order first, then ALL (stable: keeps the order inside each scope)."""
    df["_all"] = df["scope"].eq("ALL")
    df = df.sort_values(["_all", "scope"], kind="stable")
    return df.drop(columns="_all").reset_index(drop=True)


def numeric_profile(con: duckdb.DuckDBPyConnection, column: str,
                    percentiles: list[float]) -> pd.DataFrame:
    """Count, missing, zeros, negatives, min/max/mean/std and percentiles per scope."""
    c = _q(column)
    plist = ", ".join(str(p) for p in percentiles)
    df = con.execute(f"""
        SELECT COALESCE(source_file, 'ALL')          AS scope,
               COUNT(*)                              AS rows,
               COUNT(*) - COUNT({c})                 AS missing,
               COUNT(*) FILTER (WHERE {c} = 0)       AS zeros,
               COUNT(*) FILTER (WHERE {c} < 0)       AS negatives,
               MIN({c})                              AS min,
               AVG({c})                              AS mean,
               STDDEV_SAMP({c})                      AS std,
               MAX({c})                              AS max,
               QUANTILE_CONT({c}, [{plist}])         AS q
        FROM {VIEW}
        GROUP BY GROUPING SETS ((source_file), ())
    """).df()
    quantiles = pd.DataFrame(df.pop("q").tolist(),
                             columns=[percentile_label(p) for p in percentiles])
    df = pd.concat([df, quantiles], axis=1)
    df.insert(1, "column", column)
    df["missing_pct"] = df["missing"] / df["rows"] * 100
    return _scope_order(df)


def value_counts(con: duckdb.DuckDBPyConnection, column: str) -> pd.DataFrame:
    """How often each value occurs, per scope, with its share in percent."""
    c = _q(column)
    df = con.execute(f"""
        SELECT COALESCE(source_file, 'ALL') AS scope,
               CAST({c} AS VARCHAR)         AS value,
               COUNT(*)                     AS count
        FROM {VIEW}
        GROUP BY GROUPING SETS ((source_file, {c}), ({c}))
    """).df()
    df["value"] = df["value"].fillna("<missing>")
    df["pct"] = df["count"] / df.groupby("scope")["count"].transform("sum") * 100
    df.insert(1, "column", column)
    df = df.sort_values(["scope", "count"], ascending=[True, False])
    return _scope_order(df)


def datetime_profile(con: duckdb.DuckDBPyConnection, column: str) -> pd.DataFrame:
    """Earliest, latest and missing per scope, plus rows outside the file's own month."""
    c = _q(column)
    # the file's month comes from its name: yellow_tripdata_2016-01.csv -> 2016-01
    file_month = "regexp_extract(source_file, '(\\d{4}-\\d{2})', 1)"
    df = con.execute(f"""
        SELECT COALESCE(source_file, 'ALL')                                   AS scope,
               COUNT(*)                                                      AS rows,
               COUNT(*) - COUNT({c})                                         AS missing,
               MIN({c})                                                      AS earliest,
               MAX({c})                                                      AS latest,
               COUNT(*) FILTER (WHERE strftime({c}, '%Y-%m') <> {file_month}) AS outside_file_month
        FROM {VIEW}
        GROUP BY GROUPING SETS ((source_file), ())
    """).df()
    df.insert(1, "column", column)
    df["outside_file_month_pct"] = df["outside_file_month"] / df["rows"] * 100
    return _scope_order(df)
