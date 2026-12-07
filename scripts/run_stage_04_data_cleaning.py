"""Stage 04 - Data Cleaning: apply the approved quality rules DQ-01..DQ-09.

For each interim Parquet file: clean rows -> data/processed/, rejected rows with
their rule ids -> data/quarantine/. Nothing is deleted: every input row ends up
in exactly one of the two outputs, and the counts are reconciled.

Writes reports/tables/stage_04_cleaning_summary.csv and logs/stage_04_data_cleaning.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_04_data_cleaning.py
"""
from __future__ import annotations

import csv
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.analysis.profiling import register_trips  # noqa: E402
from nyc_taxi_fare.cleaning.apply_rules import (  # noqa: E402
    DUPLICATE_RULE, CleaningResult, clean_file,
)
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)
from nyc_taxi_fare.validation.quality_rules import (  # noqa: E402
    Rule, build_rules, violation_counts,
)

TOTAL_STAGES = 5
LOG_NAME = "stage_04_data_cleaning.log"
STAGE_02_SUMMARY = "stage_02_ingestion_summary.csv"
MB = 1024 ** 2


def file_plan(cfg: dict) -> list[tuple[Path, Path, Path]]:
    """(interim input, clean output, quarantine output) for every expected file."""
    suffix = cfg["cleaning"]["quarantine_suffix"]
    plan = []
    for name in cfg["raw_data"]["expected_files"]:
        stem = Path(name).stem
        plan.append((get_path(cfg, "interim_data") / f"{stem}.parquet",
                     get_path(cfg, "processed_data") / f"{stem}.parquet",
                     get_path(cfg, "quarantine_data") / f"{stem}{suffix}.parquet"))
    return plan


def setup(log, cfg: dict) -> tuple[bool, list[Rule], int]:
    """Refuse to run unless the rules are approved and all inputs exist."""
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    ok = True
    status = cfg["data_quality"]["status"]
    required = cfg["cleaning"]["required_status"]
    log_kv(log, "Rule Status", status)
    if status != required:
        log.error(f"CLN-001: data_quality.status is '{status}', must be '{required}'")
        ok = False

    missing = [i.name for i, _, _ in file_plan(cfg) if not i.exists()]
    log_kv(log, "Input Files", f"{len(file_plan(cfg)) - len(missing)}/{len(file_plan(cfg))}")
    if missing:
        log.error(f"CLN-002: Stage 02 output missing: {missing}")
        ok = False

    with open(get_path(cfg, "tables") / STAGE_02_SUMMARY, encoding="utf-8") as f:
        expected = sum(int(r["parquet_rows"]) for r in csv.DictReader(f))
    log_kv(log, "Rows From Stage 02", f"{expected:,}")

    rules = build_rules(cfg["data_quality"])
    for r in rules:
        log_kv(log, r.rule_id, f"{r.name} - {r.description}")
    log_kv(log, DUPLICATE_RULE, "exact_duplicate_rows - extra copies of identical rows")
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok, rules, expected


def _clean_in_child(interim: Path, clean_out: Path, quar_out: Path, rules: list[Rule],
                    compression: str, memory_limit: str, threads: int) -> CleaningResult:
    """Runs inside a fresh child process (see clean_all)."""
    con = connect(memory_limit, threads)
    try:
        return clean_file(con, interim, clean_out, quar_out, rules, compression)
    finally:
        con.close()


def clean_all(log, cfg: dict, rules: list[Rule]) -> list[CleaningResult]:
    """Clean every file in its own short-lived process, one file at a time.

    Measured: in one long-lived process each file got slower (the same file took
    12 s, then 23 s, then 27 s, even with a new DuckDB connection), because process
    memory fragments. A new process per file runs every file at full speed.
    """
    stage(log, 2, TOTAL_STAGES, "Cleaning")
    log.info("Cleaning STARTED")
    compression = cfg["ingestion"]["compression"]
    ing = cfg["ingestion"]["duckdb"]
    results = []
    plan = file_plan(cfg)
    for n, (interim, clean_out, quar_out) in enumerate(plan, start=1):
        log_kv(log, f"File {n}/{len(plan)}", interim.name)
        with ProcessPoolExecutor(max_workers=1, max_tasks_per_child=1) as pool:
            r = pool.submit(_clean_in_child, interim, clean_out, quar_out, rules, compression,
                            ing["memory_limit"], ing["threads"]).result()
        results.append(r)
        log_kv(log, "  Input Rows", f"{r.input_rows:,}")
        log_kv(log, "  Clean Rows", f"{r.clean_rows:,}")
        log_kv(log, "  Quarantined", f"{r.quarantine_rows:,} ({r.quarantine_pct:.3f}%)")
        log_kv(log, "  Reconciled", "YES" if r.reconciled else "NO")
        log_kv(log, "  Cleaning Time", f"{r.seconds:.1f} s")
    log_kv(log, "Cleaning Status", "COMPLETED")
    return results


def verify(log, cfg: dict, con, rules: list[Rule], results: list[CleaningResult],
           expected: int) -> bool:
    """Independent checks on the written files, not on the in-memory counts."""
    stage(log, 3, TOTAL_STAGES, "Verification")
    log.info("Verification STARTED")
    ok = True

    total_in = sum(r.input_rows for r in results)
    total_out = sum(r.clean_rows + r.quarantine_rows for r in results)
    log_kv(log, "Input = Stage 02", "YES" if total_in == expected else "NO")
    log_kv(log, "Clean + Quarantine", f"{total_out:,} of {total_in:,}")
    if total_in != expected or total_out != total_in:
        log.error(f"VER-001: rows do not reconcile (Stage 02 {expected:,}, input {total_in:,}, "
                  f"output {total_out:,})")
        ok = False

    # re-run the same rules on the written clean files: nothing may break any rule
    register_trips(con, [r.clean_file for r in results])
    v = violation_counts(con, rules)
    left = int(v[(v.scope == "ALL") & (v.rule_id == "ANY")]["violations"].iloc[0])
    log_kv(log, "Clean Rows Breaking", f"{left:,} (must be 0)")
    if left:
        log.error(f"VER-002: {left:,} rows in data/processed still break a rule")
        ok = False

    dupes = con.execute("SELECT COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM trips)) "
                        "FROM trips").fetchone()[0]
    log_kv(log, "Clean Duplicates", f"{dupes:,} (must be 0)")
    if dupes:
        log.error(f"VER-003: {dupes:,} duplicate rows in data/processed")
        ok = False

    log_kv(log, "Verification Status", "COMPLETED" if ok else "FAILED")
    return ok


def write_summary(log, cfg: dict, results: list[CleaningResult]) -> Path:
    stage(log, 4, TOTAL_STAGES, "Rule Counts And Summary Table")
    rows = []
    for r in results:
        row = {"source_file": r.source_file, "input_rows": r.input_rows,
               "clean_rows": r.clean_rows, "quarantine_rows": r.quarantine_rows,
               "quarantine_pct": round(r.quarantine_pct, 4),
               "reconciled": r.reconciled, "seconds": round(r.seconds, 1),
               "clean_mb": round(r.clean_file.stat().st_size / MB, 1),
               "quarantine_mb": round(r.quarantine_file.stat().st_size / MB, 1)}
        row.update(r.rule_counts)
        rows.append(row)
    df = pd.DataFrame(rows)
    rule_cols = list(results[0].rule_counts)
    for rid in rule_cols:
        log_kv(log, rid, f"{int(df[rid].sum()):>10,}  rows")
    out = get_path(cfg, "tables") / cfg["cleaning"]["output_table"]
    df.to_csv(out, index=False)
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Summary Table Status", "COMPLETED")
    return out


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_04", log_file, cfg["logging"]["level"])

    banner(log, "Stage 04 - Data Cleaning", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "interim_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Clean Output", get_path(cfg, "processed_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Quarantine Output", get_path(cfg, "quarantine_data").relative_to(PROJECT_ROOT))

    ing = cfg["ingestion"]["duckdb"]
    results: list[CleaningResult] = []
    ok, rules, expected = setup(log, cfg)
    if ok:
        try:
            results = clean_all(log, cfg, rules)
            con = connect(ing["memory_limit"], ing["threads"])
            try:
                ok = verify(log, cfg, con, rules, results, expected)
            finally:
                con.close()
        except (duckdb.Error, RuntimeError) as exc:
            log.error(f"CLN-900: {exc}")
            ok = False
    if results:
        write_summary(log, cfg, results)

    stage(log, 5, TOTAL_STAGES, "Summary")
    clean = sum(r.clean_rows for r in results)
    quar = sum(r.quarantine_rows for r in results)
    total = clean + quar
    log_kv(log, "Files Cleaned", f"{len(results)}/{len(file_plan(cfg))}")
    log_kv(log, "Summary Status", "COMPLETED")

    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "INPUT ROWS": f"{total:,}",
        "CLEAN ROWS": f"{clean:,} ({clean / total * 100:.3f}%)" if total else "-",
        "QUARANTINED ROWS": f"{quar:,} ({quar / total * 100:.3f}%)" if total else "-",
        "ROWS LOST": f"{expected - total:,}" if ok else "see errors",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 05 - Exploratory Data Analysis",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
