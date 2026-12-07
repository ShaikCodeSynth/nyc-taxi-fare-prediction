"""Stage 01 - Business Understanding Check.

Verifies that the business documents exist, that the business section of
config.yaml is consistent (no leakage, valid targets, clean data split),
and that every raw CSV file matches the agreed column list.
Writes logs/stage_01_business_check.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_01_business_check.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)
from nyc_taxi_fare.validation.schema import (  # noqa: E402
    classified_columns, compare_columns, find_duplicate_classifications,
    find_leakage, read_csv_header, standardise_columns,
)

TOTAL_STAGES = 4
LOG_NAME = "stage_01_business_check.log"


def check_documents(log, cfg: dict) -> tuple[bool, int]:
    stage(log, 1, TOTAL_STAGES, "Business Documents")
    log.info("Business Documents Check STARTED")
    docs_dir = get_path(cfg, "business_docs")
    required = cfg["business"]["required_documents"]
    problems = 0
    for i, name in enumerate(required, start=1):
        path = docs_dir / name
        if not path.is_file():
            problems += 1
            log.warning(f"DOC-{problems:03d}: missing document - {name}")
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        if not lines or not lines[0].startswith("# "):
            problems += 1
            log.warning(f"DOC-{problems:03d}: empty or no '# Title' line - {name}")
            continue
        log_kv(log, f"Document {i}/{len(required)}", f"{name:<26} {len(lines):>4} lines")
    found = len(required) - problems
    log_kv(log, "Documents Found", f"{found}/{len(required)}")
    log_kv(log, "Documents Status", "COMPLETED" if problems == 0 else "FAILED")
    return problems == 0, found


def check_config(log, cfg: dict) -> tuple[bool, bool]:
    """Return (config_ok, leakage_ok)."""
    stage(log, 2, TOTAL_STAGES, "Configuration Consistency")
    log.info("Configuration Check STARTED")
    b = cfg["business"]
    cols = b["columns"]
    issues: list[str] = []

    for cls in ("feature", "target", "cleaning", "forbidden"):
        log_kv(log, f"{cls.capitalize()} Columns", len(cols.get(cls, [])))
    log_kv(log, "Total Classified", len(classified_columns(cols)))

    duplicates = find_duplicate_classifications(cols)
    if duplicates:
        issues.append(f"columns in more than one class: {duplicates}")

    if b["target_column"] not in cols["target"]:
        issues.append(f"target_column '{b['target_column']}' is not in the target class")

    leakage = find_leakage(cols["feature"], cols["forbidden"] + cols["target"])
    log_kv(log, "Leakage Check", "PASS - no forbidden/target column in features"
           if not leakage else f"FAIL - {leakage}")
    if leakage:
        issues.append(f"data leakage, features include: {leakage}")

    for key, value in b["kpi_targets"].items():
        if key.endswith(("_min", "_max")) and "rate" in key and not 0 < value <= 1:
            issues.append(f"kpi_targets.{key} = {value} is not a fraction between 0 and 1")

    split = b["data_split"]
    groups = {name: set(files) for name, files in split.items()}
    all_split = set().union(*groups.values())
    unknown = sorted(all_split - set(cfg["raw_data"]["expected_files"]))
    if unknown:
        issues.append(f"data_split uses files not in raw_data.expected_files: {unknown}")
    names = list(groups)
    for i, a in enumerate(names):
        for other in names[i + 1:]:
            overlap = sorted(groups[a] & groups[other])
            if overlap:
                issues.append(f"{a} and {other} share files: {overlap}")
    for name, files in split.items():
        log_kv(log, name.replace("_", " ").title(), ", ".join(files))

    for n, text in enumerate(issues, start=1):
        log.warning(f"CFG-{n:03d}: {text}")
    log_kv(log, "Config Issues", len(issues))
    log_kv(log, "Config Status", "COMPLETED" if not issues else "FAILED")
    return not issues, not leakage


def check_raw_schema(log, cfg: dict) -> tuple[bool, int]:
    stage(log, 3, TOTAL_STAGES, "Raw Data Schema")
    log.info("Raw Schema Check STARTED")
    b = cfg["business"]
    expected = classified_columns(b["columns"])
    raw_dir = get_path(cfg, "raw_data")
    files = cfg["raw_data"]["expected_files"]
    problems, matched = 0, 0
    for i, name in enumerate(files, start=1):
        raw = read_csv_header(raw_dir / name)
        std = standardise_columns(raw, b["column_renames"])
        renamed = [f"{r} -> {s}" for r, s in zip(raw, std) if r != s]
        missing, unexpected = compare_columns(std, expected)
        ok = not missing and not unexpected
        log_kv(log, f"Raw File {i}/{len(files)}",
               f"{name}  {len(raw)} columns  {'MATCH' if ok else 'MISMATCH'}")
        if renamed:
            log_kv(log, "  Renamed", ", ".join(renamed))
        if missing:
            problems += 1
            log.warning(f"SCH-{problems:03d}: {name} missing columns {missing}")
        if unexpected:
            problems += 1
            log.warning(f"SCH-{problems:03d}: {name} unexpected columns {unexpected}")
        matched += ok
    log_kv(log, "Files Matching", f"{matched}/{len(files)}")
    log_kv(log, "Schema Status", "COMPLETED" if problems == 0 else "FAILED")
    return problems == 0, matched


def log_business_summary(log, cfg: dict) -> None:
    stage(log, 4, TOTAL_STAGES, "Business Summary")
    log.info("Business Summary STARTED")
    b = cfg["business"]
    kpi, model, ops = b["kpi_targets"], b["model_targets"], b["operational_targets"]
    log_kv(log, "Objective", "Predict fare before the ride (upfront estimate)")
    log_kv(log, "Problem Type", "Supervised regression")
    log_kv(log, "Target Column", b["target_column"])
    log_kv(log, "Accuracy KPI", f">= {kpi['accuracy_rate_min']:.0%} of trips within "
                                f"+/- ${kpi['accuracy_band_usd']:.2f}")
    log_kv(log, "Over-Estimate KPI", f"<= {kpi['large_over_estimate_rate_max']:.0%} "
                                     f"more than ${kpi['large_error_usd']:.2f} too high")
    log_kv(log, "Under-Estimate KPI", f"<= {kpi['large_under_estimate_rate_max']:.0%} "
                                      f"more than ${kpi['large_error_usd']:.2f} too low")
    log_kv(log, "MAE Target", f"<= ${model['mae_max']:.2f}")
    log_kv(log, "RMSE Target", f"<= ${model['rmse_max']:.2f}")
    log_kv(log, "Median AE Target", f"<= ${model['median_ae_max']:.2f}")
    log_kv(log, "R2 Target", f">= {model['r2_min']:.2f}")
    log_kv(log, "Beat Baseline By", f">= {model['baseline_mae_improvement_min']:.0%} lower MAE")
    log_kv(log, "Latency Target", f"< {ops['latency_ms_max']} ms")
    log_kv(log, "Drift Tolerance", f"MAE within +{ops['drift_mae_increase_max']:.0%}")
    log_kv(log, "Summary Status", "COMPLETED")


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_01", log_file, cfg["logging"]["level"])

    banner(log, "Stage 01 - Business Understanding Check", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Business Docs", get_path(cfg, "business_docs").relative_to(PROJECT_ROOT))

    docs_ok, docs_found = check_documents(log, cfg)
    config_ok, leakage_ok = check_config(log, cfg)
    schema_ok, files_matched = check_raw_schema(log, cfg)
    log_business_summary(log, cfg)

    success = all([docs_ok, config_ok, schema_ok])
    n_docs = len(cfg["business"]["required_documents"])
    n_files = len(cfg["raw_data"]["expected_files"])
    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if success else "FAILED",
        "BUSINESS DOCUMENTS": f"{docs_found}/{n_docs} OK",
        "CONFIG CONSISTENCY": "OK" if config_ok else "ISSUES FOUND",
        "LEAKAGE CHECK": "PASS" if leakage_ok else "FAIL",
        "RAW SCHEMA": f"{files_matched}/{n_files} files match",
        "MILESTONE": "M1 - Business understanding agreed" if success else "M1 - NOT MET",
        "DURATION": f"{time.perf_counter() - start:.2f} s",
        "NEXT PIPELINE": "Stage 02 - Data Ingestion",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
