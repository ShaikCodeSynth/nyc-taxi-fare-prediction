"""Stage 03 - Data Understanding: profile every column and measure data quality.

Reads the Stage 02 Parquet files (never changes them), profiles all columns,
checks codes against the data dictionary, counts violations of DQ-01..DQ-08,
and writes 5 tables to reports/tables/ and logs/stage_03_data_understanding.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_03_data_understanding.py
"""
from __future__ import annotations

import csv
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd  # noqa: E402

from nyc_taxi_fare.analysis.profiling import (  # noqa: E402
    datetime_profile, numeric_profile, register_trips, value_counts,
)
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)
from nyc_taxi_fare.validation.quality_rules import (  # noqa: E402
    build_rules, duplicate_counts, violation_counts,
)

TOTAL_STAGES = 6
LOG_NAME = "stage_03_data_understanding.log"
STAGE_02_SUMMARY = "stage_02_ingestion_summary.csv"


def save(df: pd.DataFrame, cfg: dict, key: str) -> Path:
    """Write a result table to reports/tables/ (name from config)."""
    out = get_path(cfg, "tables") / cfg["understanding"]["output_tables"][key]
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, float_format="%.6g")
    return out


def setup(log, cfg: dict, con) -> tuple[bool, int]:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    files = [get_path(cfg, "interim_data") / f.replace(".csv", ".parquet")
             for f in cfg["raw_data"]["expected_files"]]
    missing = [f.name for f in files if not f.exists()]
    if missing:
        log.error(f"UND-001: Stage 02 output missing: {missing}")
        log_kv(log, "Setup Status", "FAILED")
        return False, 0
    rows = register_trips(con, files)
    with open(get_path(cfg, "tables") / STAGE_02_SUMMARY, encoding="utf-8") as f:
        expected = sum(int(r["parquet_rows"]) for r in csv.DictReader(f))
    log_kv(log, "Parquet Files", len(files))
    log_kv(log, "Rows In View", f"{rows:,}")
    log_kv(log, "Rows From Stage 02", f"{expected:,}")
    ok = rows == expected
    if not ok:
        log.error(f"UND-002: row count {rows:,} differs from Stage 02 ({expected:,})")
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok, rows


def profile_numeric(log, cfg: dict, con) -> int:
    stage(log, 2, TOTAL_STAGES, "Numeric Column Profiles")
    log.info("Numeric Profiling STARTED")
    u = cfg["understanding"]
    frames = []
    for col in u["numeric_columns"]:
        df = numeric_profile(con, col, u["percentiles"])
        frames.append(df)
        a = df[df.scope == "ALL"].iloc[0]
        log_kv(log, col, f"missing {a['missing']:,} | neg {a['negatives']:,} | "
                         f"min {a['min']:,.2f} | p1 {a['p1']:,.2f} | p50 {a['p50']:,.2f} | "
                         f"p99 {a['p99']:,.2f} | max {a['max']:,.2f}")
    out = save(pd.concat(frames, ignore_index=True), cfg, "column_profile")
    log_kv(log, "Columns Profiled", len(frames))
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Numeric Status", "COMPLETED")
    return len(frames)


def profile_categorical(log, cfg: dict, con) -> int:
    """Value counts; codes not in the data dictionary are logged as findings."""
    stage(log, 3, TOTAL_STAGES, "Categorical Column Profiles")
    log.info("Categorical Profiling STARTED")
    u = cfg["understanding"]
    frames, findings = [], 0
    for col in u["categorical_columns"]:
        df = value_counts(con, col)
        frames.append(df)
        a = df[df.scope == "ALL"]
        shown = ", ".join(f"{v}={p:.2f}%" for v, p in zip(a["value"], a["pct"]))
        log_kv(log, col, shown)
        known = u["known_codes"].get(col)
        if known is not None:
            known_text = {str(k) for k in known}
            unknown = a[~a["value"].isin(known_text)]
            for _, row in unknown.iterrows():
                findings += 1
                log.warning(f"DICT-{findings:03d}: {col} value '{row['value']}' not in data "
                            f"dictionary ({row['count']:,} rows, {row['pct']:.3f}%)")
            unused = sorted(known_text - set(a["value"]))
            if unused:
                log_kv(log, f"  {col} unused", ", ".join(unused))
    out = save(pd.concat(frames, ignore_index=True), cfg, "value_counts")
    log_kv(log, "Columns Profiled", len(frames))
    log_kv(log, "Dictionary Findings", findings)
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Categorical Status", "COMPLETED")
    return findings


def profile_datetimes(log, cfg: dict, con) -> None:
    stage(log, 4, TOTAL_STAGES, "Datetime Column Profiles")
    log.info("Datetime Profiling STARTED")
    frames = []
    for col in cfg["understanding"]["datetime_columns"]:
        df = datetime_profile(con, col)
        frames.append(df)
        a = df[df.scope == "ALL"].iloc[0]
        log_kv(log, col, f"{a['earliest']} -> {a['latest']} | missing {a['missing']:,} | "
                         f"outside file month {a['outside_file_month']:,}")
    out = save(pd.concat(frames, ignore_index=True), cfg, "datetime_profile")
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Datetime Status", "COMPLETED")


def measure_quality(log, cfg: dict, con) -> tuple[int, float]:
    """Count violations of DQ-01..DQ-08. Nothing is removed in this stage."""
    stage(log, 5, TOTAL_STAGES, "Data Quality Rules (Measured, Not Applied)")
    log.info("Quality Measurement STARTED")
    log_kv(log, "Rule Status", cfg["data_quality"]["status"])
    rules = build_rules(cfg["data_quality"])
    v = violation_counts(con, rules)
    for _, r in v[v.scope == "ALL"].iterrows():
        log_kv(log, r["rule_id"], f"{r['violations']:>10,}  {r['violation_pct']:6.3f}%  {r['name']}")
    d = duplicate_counts(con)
    a = d[d.scope == "ALL"].iloc[0]
    log_kv(log, "DQ-08", f"{a['duplicates']:>10,}  {a['duplicate_pct']:6.3f}%  exact_duplicate_rows")
    out_v = save(v, cfg, "quality_rules")
    out_d = save(d, cfg, "duplicates")
    log_kv(log, "Tables", f"{out_v.name}, {out_d.name}")
    any_row = v[(v.scope == "ALL") & (v.rule_id == "ANY")].iloc[0]
    log_kv(log, "Quality Status", "COMPLETED")
    return int(any_row["violations"]), float(any_row["violation_pct"])


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_03", log_file, cfg["logging"]["level"])

    banner(log, "Stage 03 - Data Understanding", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "interim_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Mode", "READ ONLY - data is profiled, not changed")

    ing = cfg["ingestion"]["duckdb"]
    con = connect(ing["memory_limit"], ing["threads"])
    ok, rows, findings, any_rows, any_pct = False, 0, 0, 0, 0.0
    try:
        ok, rows = setup(log, cfg, con)
        if ok:
            profile_numeric(log, cfg, con)
            findings = profile_categorical(log, cfg, con)
            profile_datetimes(log, cfg, con)
            any_rows, any_pct = measure_quality(log, cfg, con)
    finally:
        con.close()

    stage(log, 6, TOTAL_STAGES, "Summary")
    tables = list(cfg["understanding"]["output_tables"].values()) if ok else []
    log_kv(log, "Tables Written", len(tables))
    for name in tables:
        log_kv(log, "  Table", name)
    log_kv(log, "Summary Status", "COMPLETED")

    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "ROWS PROFILED": f"{rows:,}",
        "COLUMNS PROFILED": "19/19" if ok else "-",
        "DICTIONARY FINDINGS": findings,
        "ROWS BREAKING A RULE": f"{any_rows:,} ({any_pct:.3f}%) - measured, not removed",
        "RESULT TABLES": f"{len(tables)} in reports\\tables",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 04 - Data Cleaning & Validation",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
