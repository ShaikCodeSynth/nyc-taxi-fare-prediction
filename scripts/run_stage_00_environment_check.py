"""Stage 00 - Environment Setup Verification.

Checks the Python environment, packages, project folders and raw data,
and writes logs/stage_00_environment_check.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_00_environment_check.py
"""
from __future__ import annotations

import importlib
import platform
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

TOTAL_STAGES = 4
LOG_NAME = "stage_00_environment_check.log"

# (import name, display name, purpose)
REQUIRED_PACKAGES = [
    ("pandas", "pandas", "core"), ("numpy", "numpy", "core"),
    ("pyarrow", "pyarrow", "core"), ("duckdb", "duckdb", "big data"),
    ("matplotlib", "matplotlib", "charts"), ("seaborn", "seaborn", "charts"),
    ("plotly", "plotly", "charts"), ("sklearn", "scikit-learn", "machine learning"),
    ("lightgbm", "lightgbm", "machine learning"), ("shap", "shap", "explainability"),
    ("yaml", "pyyaml", "config"), ("pytest", "pytest", "testing"),
    ("streamlit", "streamlit", "app"), ("fastapi", "fastapi", "api"),
    ("uvicorn", "uvicorn", "api"), ("reportlab", "reportlab", "pdf guides"),
]


def windows_name() -> str:
    """platform.release() says '10' on Windows 11; Windows 11 starts at build 22000."""
    if platform.system() != "Windows":
        return f"{platform.system()} {platform.release()}"
    build = int(platform.version().split(".")[-1])
    return f"Windows {'11' if build >= 22000 else platform.release()} (build {build})"


def check_system(log) -> bool:
    stage(log, 1, TOTAL_STAGES, "System Check")
    log.info("System Check STARTED")
    log_kv(log, "Operating System", windows_name())
    log_kv(log, "Python Version", platform.python_version())
    log_kv(log, "Python Executable", sys.executable)
    in_env = "ds_env" in Path(sys.executable).parts
    log_kv(log, "Using ds_env", "YES" if in_env else "NO")
    if not in_env:
        log.warning("ENV-001: Python is not running from the project ds_env")
    log_kv(log, "System Check Status", "COMPLETED" if in_env else "FAILED")
    return in_env


def check_packages(log) -> tuple[bool, int]:
    stage(log, 2, TOTAL_STAGES, "Package Verification")
    log.info("Package Verification STARTED")
    failed = 0
    for import_name, display, purpose in REQUIRED_PACKAGES:
        try:
            module = importlib.import_module(import_name)
            version = getattr(module, "__version__", "unknown")
            log_kv(log, display, f"{version:<10} ({purpose})")
        except Exception as exc:  # any failure (missing module, blocked DLL) counts
            failed += 1
            log.error(f"PKG-{failed:03d}: {display} import failed - {exc}")
    ok_count = len(REQUIRED_PACKAGES) - failed
    log_kv(log, "Packages OK", f"{ok_count}/{len(REQUIRED_PACKAGES)}")
    log_kv(log, "Package Status", "COMPLETED" if failed == 0 else "FAILED")
    return failed == 0, ok_count


def check_structure(log, cfg: dict) -> bool:
    stage(log, 3, TOTAL_STAGES, "Project Structure")
    log.info("Project Structure Check STARTED")
    missing = 0
    for key in cfg["paths"]:
        path = get_path(cfg, key)
        exists = path.is_dir()
        log_kv(log, key, f"{'OK     ' if exists else 'MISSING'} {path.relative_to(PROJECT_ROOT)}")
        if not exists:
            missing += 1
            log.warning(f"DIR-{missing:03d}: folder missing - {path}")
    log_kv(log, "Folders Checked", len(cfg["paths"]))
    log_kv(log, "Folders Missing", missing)
    log_kv(log, "Structure Status", "COMPLETED" if missing == 0 else "FAILED")
    return missing == 0


def check_raw_data(log, cfg: dict) -> tuple[bool, int, float]:
    stage(log, 4, TOTAL_STAGES, "Raw Data Availability")
    log.info("Raw Data Check STARTED")
    raw_dir = get_path(cfg, "raw_data")
    expected = cfg["raw_data"]["expected_files"]
    problems, found, total_gb = 0, 0, 0.0
    for i, name in enumerate(expected, start=1):
        f = raw_dir / name
        if not f.exists():
            problems += 1
            log.warning(f"DATA-{problems:03d}: missing file - {name}")
            continue
        size_gb = f.stat().st_size / 1024**3
        if size_gb == 0:
            problems += 1
            log.warning(f"DATA-{problems:03d}: empty file - {name}")
            continue
        found += 1
        total_gb += size_gb
        log_kv(log, f"Raw File {i}/{len(expected)}", f"{name}  {size_gb:.2f} GB")
    log_kv(log, "Files Expected", len(expected))
    log_kv(log, "Files Found", found)
    log_kv(log, "Total Raw Size", f"{total_gb:.2f} GB")
    log_kv(log, "Raw Data Status", "COMPLETED" if problems == 0 else "FAILED")
    return problems == 0, found, total_gb


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_00", log_file, cfg["logging"]["level"])

    banner(log, "Stage 00 - Environment Setup Verification", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Project Root", PROJECT_ROOT)

    system_ok = check_system(log)
    packages_ok, ok_count = check_packages(log)
    structure_ok = check_structure(log, cfg)
    data_ok, files_found, raw_gb = check_raw_data(log, cfg)

    success = all([system_ok, packages_ok, structure_ok, data_ok])
    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if success else "FAILED",
        "PYTHON": platform.python_version(),
        "PACKAGES": f"{ok_count}/{len(REQUIRED_PACKAGES)} OK",
        "PROJECT STRUCTURE": "OK" if structure_ok else "INCOMPLETE",
        "RAW DATA": f"{files_found} files, {raw_gb:.2f} GB",
        "DURATION": f"{time.perf_counter() - start:.2f} s",
        "NEXT PIPELINE": "Stage 01 - Business Understanding",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
