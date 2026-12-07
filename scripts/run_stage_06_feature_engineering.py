"""Stage 06 - Feature Engineering: build the approved booking-time features.

For each clean month in data/processed: write data/features/<month>.parquet with
the 14 approved features (config.yaml, features), the target fare_amount and
source_file. Then verify the files and profile every feature per data split.

Writes reports/tables/stage_06_feature_summary.csv and logs/stage_06_feature_engineering.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_06_feature_engineering.py
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.features.build_features import (  # noqa: E402
    KEEP, TARGET, build_feature_file, feature_columns,
)
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 5
LOG_NAME = "stage_06_feature_engineering.log"
MB = 1024 ** 2
CHECKS = {          # feature group -> SQL condition every value must meet
    "time": {"hour": "BETWEEN 0 AND 23", "day_of_week": "BETWEEN 1 AND 7",
             "is_weekend": "IN (0, 1)"},
}


def plan(cfg: dict) -> list[tuple[str, Path, Path]]:
    """(split, clean input, feature output) for every month, in split order."""
    out = []
    for split in ("train_files", "test_files", "drift_files"):
        for f in cfg["business"]["data_split"][split]:
            stem = Path(f).stem
            out.append((split.replace("_files", ""), get_path(cfg, "processed_data") / f"{stem}.parquet",
                        get_path(cfg, "features_data") / f"{stem}.parquet"))
    return out


def _build_in_child(clean: Path, out: Path, features_cfg: dict, airports: dict,
                    compression: str, memory_limit: str, threads: int) -> tuple[int, float]:
    """Runs in a fresh process (Stage 04 lesson: one long process slows down)."""
    start = time.perf_counter()
    con = connect(memory_limit, threads)
    try:
        return build_feature_file(con, clean, out, features_cfg, airports, compression), \
            time.perf_counter() - start
    finally:
        con.close()


def setup(log, cfg: dict) -> bool:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    ok = True
    status = cfg["features"]["status"]
    log_kv(log, "Feature Set Status", status)
    if status != "approved":
        log.error(f"FEA-001: features.status is '{status}', must be 'approved'")
        ok = False
    missing = [c.name for _, c, _ in plan(cfg) if not c.exists()]
    log_kv(log, "Clean Files", f"{len(plan(cfg)) - len(missing)}/{len(plan(cfg))}")
    if missing:
        log.error(f"FEA-002: Stage 04 output missing: {missing}")
        ok = False
    for group, names in cfg["features"]["model_features"].items():
        log_kv(log, f"  {group}", ", ".join(names))
    log_kv(log, "Model Features", len(feature_columns(cfg["features"])))
    log_kv(log, "Dropped", ", ".join(cfg["features"]["dropped"]))
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok


def build_all(log, cfg: dict) -> list[dict]:
    stage(log, 2, TOTAL_STAGES, "Build Feature Files")
    log.info("Build STARTED")
    ing = cfg["ingestion"]["duckdb"]
    results = []
    for n, (split, clean, out) in enumerate(plan(cfg), start=1):
        log_kv(log, f"File {n}/{len(plan(cfg))}", f"{out.name} ({split})")
        with ProcessPoolExecutor(max_workers=1, max_tasks_per_child=1) as pool:
            rows, secs = pool.submit(_build_in_child, clean, out, cfg["features"],
                                     cfg["eda"]["airports"], cfg["ingestion"]["compression"],
                                     ing["memory_limit"], ing["threads"]).result()
        log_kv(log, "  Rows", f"{rows:,}")
        log_kv(log, "  Size", f"{out.stat().st_size / MB:.0f} MB")
        log_kv(log, "  Build Time", f"{secs:.1f} s")
        results.append({"split": split, "file": out, "rows": rows})
    log_kv(log, "Build Status", "COMPLETED")
    return results


def verify(log, cfg: dict, con, results: list[dict]) -> bool:
    """Checks on the written files."""
    stage(log, 3, TOTAL_STAGES, "Verification")
    log.info("Verification STARTED")
    ok = True
    expected_cols = feature_columns(cfg["features"]) + [TARGET] + KEEP
    summary = pd.read_csv(get_path(cfg, "tables") / cfg["cleaning"]["output_table"])
    clean_rows = dict(zip(summary.source_file, summary.clean_rows))
    flags = cfg["features"]["model_features"]["airports"]
    checks = {**CHECKS["time"], **{f: "IN (0, 1)" for f in flags}}

    for r in results:
        path = r["file"].as_posix()
        cols = [c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()]
        rows_ok = r["rows"] == clean_rows[r["file"].name]
        cols_ok = cols == expected_cols
        nulls = con.execute("SELECT " + " + ".join(f"COUNT(*) FILTER (WHERE {c} IS NULL)"
                                                   for c in expected_cols)
                            + f" FROM read_parquet('{path}')").fetchone()[0]
        bad = con.execute("SELECT " + " + ".join(f"COUNT(*) FILTER (WHERE NOT ({c} {cond}))"
                                                 for c, cond in checks.items())
                          + f" FROM read_parquet('{path}')").fetchone()[0]
        log_kv(log, r["file"].stem[-7:], f"rows = Stage 04: {'YES' if rows_ok else 'NO'} | "
                                         f"columns: {'OK' if cols_ok else 'WRONG'} | "
                                         f"missing: {nulls} | out of range: {bad}")
        if not rows_ok:
            log.error(f"VER-001: {r['file'].name} has {r['rows']:,} rows, Stage 04 clean "
                      f"{clean_rows[r['file'].name]:,}")
        if not cols_ok:
            log.error(f"VER-002: {r['file'].name} columns {cols} != approved {expected_cols}")
        if nulls:
            log.error(f"VER-003: {r['file'].name} has {nulls} missing values")
        if bad:
            log.error(f"VER-004: {r['file'].name} has {bad} values out of range")
        ok &= rows_ok and cols_ok and nulls == 0 and bad == 0
    log_kv(log, "Verification Status", "COMPLETED" if ok else "FAILED")
    return ok


def profile(log, cfg: dict, con, results: list[dict]) -> Path:
    """Mean, std, min, max of every feature and the target, per data split."""
    stage(log, 4, TOTAL_STAGES, "Feature Profile Per Split")
    cols = feature_columns(cfg["features"]) + [TARGET]
    frames = []
    for split in ("train", "test", "drift"):
        files = ", ".join(f"'{r['file'].as_posix()}'" for r in results if r["split"] == split)
        stats = ", ".join(f"AVG({c}), STDDEV({c}), MIN({c}), MAX({c})" for c in cols)
        row = con.execute(f"SELECT COUNT(*), {stats} FROM read_parquet([{files}])").fetchone()
        for i, c in enumerate(cols):
            mean, std, lo, hi = row[1 + 4 * i: 5 + 4 * i]
            frames.append({"split": split, "feature": c, "rows": row[0], "mean": mean,
                           "std": std, "min": lo, "max": hi})
    df = pd.DataFrame(frames)
    wide = df.pivot(index="feature", columns="split", values="mean").reindex(cols)
    for c in cols:
        w = wide.loc[c]
        log_kv(log, c, f"mean train {w['train']:9.4f} | test {w['test']:9.4f} | "
                       f"drift {w['drift']:9.4f}")
    out = get_path(cfg, "tables") / cfg["features"]["output_table"]
    df.to_csv(out, index=False, float_format="%.6g")
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    log_kv(log, "Profile Status", "COMPLETED")
    return out


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_06", log_file, cfg["logging"]["level"])

    banner(log, "Stage 06 - Feature Engineering", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "processed_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Output", get_path(cfg, "features_data").relative_to(PROJECT_ROOT))

    ok, results = setup(log, cfg), []
    if ok:
        try:
            results = build_all(log, cfg)
            ing = cfg["ingestion"]["duckdb"]
            con = connect(ing["memory_limit"], ing["threads"])
            try:
                ok = verify(log, cfg, con, results)
                if ok:
                    profile(log, cfg, con, results)
            finally:
                con.close()
        except (duckdb.Error, RuntimeError, KeyError) as exc:
            log.error(f"FEA-900: {exc}")
            ok = False

    stage(log, 5, TOTAL_STAGES, "Summary")
    by_split = {s: sum(r["rows"] for r in results if r["split"] == s)
                for s in ("train", "test", "drift")}
    for s, n in by_split.items():
        log_kv(log, f"{s.title()} Rows", f"{n:,}")
    log_kv(log, "Summary Status", "COMPLETED")

    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "FEATURE FILES": f"{len(results)} in data\\features",
        "MODEL FEATURES": len(feature_columns(cfg["features"])),
        "TRAIN / TEST / DRIFT": f"{by_split['train']:,} / {by_split['test']:,} / "
                                f"{by_split['drift']:,}",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 07 - Modeling",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
