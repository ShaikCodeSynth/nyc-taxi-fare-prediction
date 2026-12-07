"""Data quality rules DQ-01..DQ-09 (data_requirements.md, section 4).

Each rule is an SQL condition that is TRUE when a row BREAKS the rule.
Stage 03 counts violations; Stage 04 reuses the same rules to quarantine rows,
so measuring and cleaning can never disagree.
"""
from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

VIEW = "trips"
FILE_MONTH_SQL = "regexp_extract(source_file, '(\\d{4}-\\d{2})', 1)"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    description: str
    violation_sql: str      # TRUE when the row breaks the rule (NULLs count as breaking)


def build_rules(dq: dict) -> list[Rule]:
    """Create DQ-01..DQ-07 and DQ-09 from the data_quality section of config.yaml.

    DQ-08 (exact duplicates) compares rows with each other, so it is
    measured separately by duplicate_counts().
    """
    b = dq["nyc_bounds"]

    def outside(lat: str, lon: str) -> str:
        return (f"NOT ({lat} BETWEEN {b['lat_min']} AND {b['lat_max']} "
                f"AND {lon} BETWEEN {b['lon_min']} AND {b['lon_max']})")

    duration_min = "date_diff('second', tpep_pickup_datetime, tpep_dropoff_datetime) / 60.0"
    excluded = ", ".join(str(int(p)) for p in dq["excluded_payment_types"])
    ratecodes = ", ".join(str(int(c)) for c in dq["allowed_ratecodes"])

    rules = [
        Rule("DQ-01", "coordinates_outside_nyc",
             f"Pickup or dropoff outside lat {b['lat_min']}..{b['lat_max']}, "
             f"lon {b['lon_min']}..{b['lon_max']}",
             f"({outside('pickup_latitude', 'pickup_longitude')} "
             f"OR {outside('dropoff_latitude', 'dropoff_longitude')})"),
        Rule("DQ-02", "fare_out_of_range",
             f"fare_amount not between ${dq['fare_min']:.2f} and ${dq['fare_max']:.2f}",
             f"NOT (fare_amount BETWEEN {dq['fare_min']} AND {dq['fare_max']})"),
        Rule("DQ-03", "passenger_count_out_of_range",
             f"passenger_count not between {dq['passenger_min']} and {dq['passenger_max']}",
             f"NOT (passenger_count BETWEEN {dq['passenger_min']} AND {dq['passenger_max']})"),
        Rule("DQ-04", "duration_out_of_range",
             f"Trip duration not between {dq['duration_min_minutes']} and "
             f"{dq['duration_max_minutes']} minutes (includes dropoff before pickup)",
             f"NOT ({duration_min} BETWEEN {dq['duration_min_minutes']} "
             f"AND {dq['duration_max_minutes']})"),
        Rule("DQ-05", "distance_out_of_range",
             f"trip_distance not > 0 and <= {dq['distance_max_miles']} miles",
             f"NOT (trip_distance > 0 AND trip_distance <= {dq['distance_max_miles']})"),
        Rule("DQ-06", "excluded_payment_type",
             f"payment_type is one of {excluded} (No charge, Dispute, Voided)",
             f"payment_type IN ({excluded})"),
        Rule("DQ-07", "pickup_outside_file_month",
             "Pickup date not inside the month of its source file",
             f"strftime(tpep_pickup_datetime, '%Y-%m') <> {FILE_MONTH_SQL}"),
        # allow-list: unknown codes (e.g. 99) are caught without being named
        Rule("DQ-09", "ratecode_not_predictable",
             f"RatecodeID not one of {ratecodes} (5 Negotiated and unknown codes)",
             f"RatecodeID NOT IN ({ratecodes})"),
    ]
    # a NULL makes a comparison unknown; COALESCE(..., TRUE) treats it as a violation
    return [Rule(r.rule_id, r.name, r.description, f"COALESCE({r.violation_sql}, TRUE)")
            for r in rules]


def any_violation_sql(rules: list[Rule]) -> str:
    """TRUE when a row breaks at least one rule."""
    return "(" + " OR ".join(r.violation_sql for r in rules) + ")"


def violation_counts(con: duckdb.DuckDBPyConnection, rules: list[Rule]) -> pd.DataFrame:
    """Rows breaking each rule, plus rows breaking ANY rule, per scope (files + ALL).

    One pass over the data. A row breaking several rules is counted once in 'ANY'.
    """
    columns = [f"COUNT(*) FILTER (WHERE {r.violation_sql}) AS \"{r.rule_id}\"" for r in rules]
    columns.append(f"COUNT(*) FILTER (WHERE {any_violation_sql(rules)}) AS \"ANY\"")
    wide = con.execute(f"""
        SELECT COALESCE(source_file, 'ALL') AS scope, COUNT(*) AS rows, {', '.join(columns)}
        FROM {VIEW}
        GROUP BY GROUPING SETS ((source_file), ())
    """).df()

    long = wide.melt(id_vars=["scope", "rows"], var_name="rule_id", value_name="violations")
    long["violation_pct"] = long["violations"] / long["rows"] * 100
    info = {r.rule_id: (r.name, r.description) for r in rules}
    info["ANY"] = ("any_rule", "Rows breaking at least one of the rules above")
    long["name"] = long["rule_id"].map(lambda k: info[k][0])
    long["description"] = long["rule_id"].map(lambda k: info[k][1])
    long["_all"] = long["scope"].eq("ALL")
    long["_any"] = long["rule_id"].eq("ANY")          # the total goes last in each scope
    long = (long.sort_values(["_all", "scope", "_any", "rule_id"], kind="stable")
                .drop(columns=["_all", "_any"]))
    return long[["scope", "rule_id", "name", "rows", "violations", "violation_pct", "description"]]


def duplicate_counts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """DQ-08: exact duplicate rows (all columns equal) per source file.

    'duplicates' = extra copies, i.e. rows minus distinct rows.
    """
    df = con.execute(f"""
        WITH per_file AS (
            SELECT source_file, COUNT(*) AS rows FROM {VIEW} GROUP BY source_file
        ),
        distinct_per_file AS (
            SELECT source_file, COUNT(*) AS distinct_rows
            FROM (SELECT DISTINCT * FROM {VIEW}) GROUP BY source_file
        )
        SELECT p.source_file AS scope, p.rows, d.distinct_rows,
               p.rows - d.distinct_rows AS duplicates
        FROM per_file p JOIN distinct_per_file d USING (source_file)
        ORDER BY scope
    """).df()
    total = pd.DataFrame([{"scope": "ALL", "rows": df["rows"].sum(),
                           "distinct_rows": df["distinct_rows"].sum(),
                           "duplicates": df["duplicates"].sum()}])
    df = pd.concat([df, total], ignore_index=True)
    df["duplicate_pct"] = df["duplicates"] / df["rows"] * 100
    return df
