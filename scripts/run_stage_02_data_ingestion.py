"""Stage 02 - Data Ingestion: raw CSV -> typed, compressed Parquet.

Converts every file in raw_data.expected_files with DuckDB, standardises
column names and types, verifies row counts and schemas, and writes
logs/stage_02_data_ingestion.log and reports/tables/stage_02_ingestion_summary.csv.

Run from the project root (ds_env activated):
    python scripts/run_stage_02_data_ingestion.py
"""
from __future__ import annotations

import csv
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import (  # noqa: E402
    ConversionResult, connect, convert_csv_to_parquet, parquet_schema,
)
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)
from nyc_taxi_fare.validation.schema import read_csv_header, standardise_columns  # noqa: E402

TOTAL_STAGES = 4
LOG_NAME = "stage_02_data_ingestion.log"
SUMMARY_NAME = "stage_02_ingestion_summary.csv"
GB = 1024 ** 3


def setup(log, cfg: dict) -> tuple[bool, dict[str, list[str]]]:
    """Check inputs before any heavy work. Returns (ok, {file: raw header})."""
    stage(log, 1, TOTAL_STAGES, "Setup And Input Check")
    log.info("Setup STARTED")
    ing = cfg["ingestion"]
    log_kv(log, "DuckDB Version", duckdb.__version__)
    log_kv(log, "Memory Limit", ing["duckdb"]["memory_limit"])
    log_kv(log, "Threads", ing["duckdb"]["threads"])
    log_kv(log, "Compression", ing["compression"])
    log_kv(log, "Output Folder", get_path(cfg, "interim_data").relative_to(PROJECT_ROOT))

    raw_dir = get_path(cfg, "raw_data")
    renames = cfg["business"]["column_renames"]
    files = cfg["raw_data"]["expected_files"]
    headers, problems = {}, 0
    for i, name in enumerate(files, start=1):
        path = raw_dir / name
        if not path.is_file():
            problems += 1
            log.error(f"ING-{problems:03d}: missing input file - {name}")
            continue
        header = read_csv_header(path)
        untyped = [c for c in standardise_columns(header, renames)
                   if c not in ing["column_types"]]
        if untyped:
            problems += 1
            log.error(f"ING-{problems:03d}: {name} has columns without a type: {untyped}")
            continue
        headers[name] = header
        log_kv(log, f"Input {i}/{len(files)}",
               f"{name}  {path.stat().st_size / GB:.2f} GB  {len(header)} columns")
    log_kv(log, "Setup Status", "COMPLETED" if problems == 0 else "FAILED")
    return problems == 0, headers


def convert_all(log, cfg: dict, headers: dict[str, list[str]]) -> list[ConversionResult]:
    stage(log, 2, TOTAL_STAGES, "CSV To Parquet Conversion")
    log.info("Conversion STARTED")
    ing = cfg["ingestion"]
    raw_dir, out_dir = get_path(cfg, "raw_data"), get_path(cfg, "interim_data")
    con = connect(ing["duckdb"]["memory_limit"], ing["duckdb"]["threads"])
    results = []
    try:
        for i, (name, header) in enumerate(headers.items(), start=1):
            log.info(f"Converting {i}/{len(headers)}: {name}")
            result = convert_csv_to_parquet(
                con, raw_dir / name, out_dir / name.replace(".csv", ".parquet"),
                header, cfg["business"]["column_renames"], ing["column_types"],
                ing["compression"], ing["add_source_file_column"])
            results.append(result)
            log_kv(log, "  Rows", f"{result.parquet_rows:,}")
            log_kv(log, "  Size", f"{result.csv_bytes / GB:.2f} GB -> "
                                  f"{result.parquet_bytes / GB:.2f} GB "
                                  f"({result.compression_ratio:.0%} of CSV)")
            log_kv(log, "  Conversion Time", f"{result.seconds:.1f} s")
    finally:
        con.close()
    log_kv(log, "Files Converted", f"{len(results)}/{len(headers)}")
    log_kv(log, "Conversion Status", "COMPLETED" if len(results) == len(headers) else "FAILED")
    return results


def verify(log, cfg: dict, results: list[ConversionResult]) -> bool:
    stage(log, 3, TOTAL_STAGES, "Verification")
    log.info("Verification STARTED")
    ing = cfg["ingestion"]
    expected = list(ing["column_types"].items())
    if ing["add_source_file_column"]:
        expected.append(("source_file", "VARCHAR"))
    expected_set = set(expected)

    problems, schemas = 0, set()
    con = connect(ing["duckdb"]["memory_limit"], ing["duckdb"]["threads"])
    try:
        for r in results:
            if r.rows_match:
                log_kv(log, r.source_file, f"rows OK  CSV {r.csv_rows:,} = Parquet {r.parquet_rows:,}")
            else:
                problems += 1
                log.error(f"VER-{problems:03d}: {r.source_file} row mismatch "
                          f"CSV {r.csv_rows:,} vs Parquet {r.parquet_rows:,} "
                          f"(difference {r.csv_rows - r.parquet_rows:+,})")
            schema = parquet_schema(con, r.output_file)
            schemas.add(tuple(schema))
            if set(schema) != expected_set:
                problems += 1
                diff = sorted(set(schema) ^ expected_set)
                log.error(f"VER-{problems:03d}: {r.source_file} schema differs: {diff}")
    finally:
        con.close()

    log_kv(log, "Columns Per File", len(expected))
    log_kv(log, "Identical Schemas", "YES" if len(schemas) == 1 else f"NO ({len(schemas)} variants)")
    if len(schemas) > 1:
        problems += 1
        log.error(f"VER-{problems:03d}: Parquet files do not share one schema")
    log_kv(log, "Verification Issues", problems)
    log_kv(log, "Verification Status", "COMPLETED" if problems == 0 else "FAILED")
    return problems == 0


def write_summary(log, cfg: dict, results: list[ConversionResult]) -> Path:
    stage(log, 4, TOTAL_STAGES, "Summary")
    log.info("Summary STARTED")
    out = get_path(cfg, "tables") / SUMMARY_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["source_file", "output_file", "csv_rows", "parquet_rows",
                         "rows_match", "csv_gb", "parquet_gb", "compression_ratio", "seconds"])
        for r in results:
            writer.writerow([r.source_file, r.output_file.name, r.csv_rows, r.parquet_rows,
                             r.rows_match, f"{r.csv_bytes / GB:.3f}", f"{r.parquet_bytes / GB:.3f}",
                             f"{r.compression_ratio:.3f}", f"{r.seconds:.1f}"])
    total_rows = sum(r.parquet_rows for r in results)
    csv_gb = sum(r.csv_bytes for r in results) / GB
    pq_gb = sum(r.parquet_bytes for r in results) / GB
    log_kv(log, "Total Rows", f"{total_rows:,}")
    log_kv(log, "Total CSV Size", f"{csv_gb:.2f} GB")
    log_kv(log, "Total Parquet Size", f"{pq_gb:.2f} GB")
    log_kv(log, "Space Saved", f"{csv_gb - pq_gb:.2f} GB ({1 - pq_gb / csv_gb:.0%})" if csv_gb else "-")
    log_kv(log, "Summary Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Summary Status", "COMPLETED")
    return out


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_02", log_file, cfg["logging"]["level"])

    banner(log, "Stage 02 - Data Ingestion", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "raw_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Destination", get_path(cfg, "interim_data").relative_to(PROJECT_ROOT))

    setup_ok, headers = setup(log, cfg)
    results: list[ConversionResult] = []
    verified = False
    if setup_ok:
        try:
            results = convert_all(log, cfg, headers)
            verified = verify(log, cfg, results)
        except duckdb.Error as exc:            # e.g. a value that does not fit its type
            log.error(f"ING-900: DuckDB stopped the conversion - {exc}")
    summary = write_summary(log, cfg, results) if results else None

    n_files = len(cfg["raw_data"]["expected_files"])
    success = setup_ok and verified and len(results) == n_files
    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if success else "FAILED",
        "FILES CONVERTED": f"{len(results)}/{n_files}",
        "TOTAL ROWS": f"{sum(r.parquet_rows for r in results):,}",
        "ROW CHECK": "PASS" if results and all(r.rows_match for r in results) else "FAIL",
        "SCHEMA CHECK": "PASS" if verified else "FAIL",
        "OUTPUT": get_path(cfg, "interim_data").relative_to(PROJECT_ROOT),
        "SUMMARY TABLE": summary.relative_to(PROJECT_ROOT) if summary else "-",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 03 - Data Understanding",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
