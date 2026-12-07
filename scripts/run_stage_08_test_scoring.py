"""Stage 08 - Test scoring: score the unseen test month ONCE with the Stage 07 models.

Scores the selected model (models/selected_model.json) and the baseline on the test
month, compares the metrics with the Stage 01 targets, saves every prediction and
writes the "score once" guard file LAST. While the guard exists this script refuses
to run (EVL-001): the test result is final and the model is not changed afterwards.

Writes data/predictions/stage_08_test_predictions.parquet,
reports/tables/stage_08_test_metrics.csv, models/test_evaluation.json and
logs/stage_08_test_scoring.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_08_test_scoring.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402
import lightgbm as lgb  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.analysis.eda import split_files  # noqa: E402
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.evaluation import scoring  # noqa: E402
from nyc_taxi_fare.features.build_features import TARGET  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.modeling.metrics import check_targets, regression_metrics  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 5
LOG_NAME = "stage_08_test_scoring.log"
CHUNK_ROWS = 1_000_000


def setup(log, cfg: dict) -> bool:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    ok = True
    ev = cfg["evaluation"]
    log_kv(log, "Evaluation Status", ev["status"])
    if ev["status"] != "approved":
        log.error(f"EVL-004: evaluation.status is '{ev['status']}', must be 'approved'")
        ok = False
    guard = scoring.guard_path(cfg)
    try:
        scoring.check_guard(guard)
        log_kv(log, "Score-Once Guard", f"{guard.name} absent - test month not scored yet")
    except scoring.GuardError as exc:
        log.error(f"EVL-001: {exc}")
        ok = False
    sel = get_path(cfg, "models") / "selected_model.json"
    if sel.exists():
        record = json.loads(sel.read_text(encoding="utf-8"))
        log_kv(log, "Selected Model", f"{record['model']} ({record['file']}, "
                                      f"selected {record['selected_at']})")
    else:
        log.error("EVL-002: models/selected_model.json missing - run Stage 07 first")
        ok = False
    files = split_files(cfg, "test_files", folder="features_data")
    missing = [p.name for p in files if not p.exists()]
    log_kv(log, "Test Month", ", ".join(p.name for p in files))
    if missing:
        log.error(f"EVL-003: Stage 06 output missing: {missing}")
        ok = False
    log_kv(log, "LightGBM Version", lgb.__version__)
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok


def load(log, cfg: dict, con) -> pd.DataFrame:
    stage(log, 2, TOTAL_STAGES, "Load Test Month")
    start = time.perf_counter()
    df = scoring.load_scoring_frame(con, cfg, "test")
    log_kv(log, "Rows", f"{len(df):,}")
    log_kv(log, "Pickup Dates", f"{df['pickup_date'].min():%Y-%m-%d} to {df['pickup_date'].max():%Y-%m-%d}")
    log_kv(log, "Model Input", f"{scoring.model_input(df, cfg).shape[1]} features")
    log_kv(log, "Load Time", f"{time.perf_counter() - start:.1f} s")
    log_kv(log, "Load Status", "COMPLETED")
    return df


def score(log, cfg: dict, df: pd.DataFrame) -> dict[str, dict]:
    stage(log, 3, TOTAL_STAGES, "Score Models")
    x = scoring.model_input(df, cfg)
    info = {}
    for role, (name, predict) in scoring.load_models(cfg).items():
        log_kv(log, f"Model ({role})", name)
        start = time.perf_counter()

        def progress(done: int, total: int, _s=start) -> None:
            log_kv(log, "  Scored", f"{done:>12,} / {total:,} | {time.perf_counter() - _s:7.0f} s")

        col = scoring.PREDICTION_COLUMNS[role]
        df[col] = scoring.predict_in_chunks(predict, x, CHUNK_ROWS,
                                            progress if role == "selected" else None)
        info[role] = {"model": name, "seconds": time.perf_counter() - start, "column": col}
        log_kv(log, "  Score Time", f"{info[role]['seconds']:.1f} s")
    log_kv(log, "Scoring Status", "COMPLETED")
    return info


def evaluate(log, cfg: dict, con, df: pd.DataFrame, info: dict) -> dict:
    stage(log, 4, TOTAL_STAGES, "Metrics, Targets And Outputs")
    business, metrics = cfg["business"], cfg["modeling"]["metrics"]
    k = business["kpi_targets"]
    results = {}
    for role, i in info.items():
        m = regression_metrics(df[TARGET], df[i["column"]], k["accuracy_band_usd"], k["large_error_usd"])
        results[role] = {**i, **m, "met": check_targets(m, business)}
    gain = 1 - results["selected"]["mae"] / results["baseline"]["mae"]
    gain_ok = gain >= business["model_targets"]["baseline_mae_improvement_min"]

    rows = []
    for role, r in results.items():
        met = r["met"]
        rows.append({"role": role, "model": r["model"], "rows": r["rows"],
                     **{m: r[m] for m in metrics}, **{f"met_{m}": met[m] for m in metrics},
                     "targets_met": sum(met.values()),
                     "gain_over_baseline": gain if role == "selected" else 0.0,
                     "score_seconds": r["seconds"]})
        log_kv(log, f"{role} ({r['model']})",
               f"MAE ${r['mae']:.4f} | RMSE ${r['rmse']:.4f} | median ${r['median_ae']:.4f} | "
               f"R2 {r['r2']:.4f}")
        log_kv(log, "", f"within $2.50 {r['within_band_rate']:.2%} | over > $5 "
                        f"{r['large_over_estimate_rate']:.2%} | under > $5 "
                        f"{r['large_under_estimate_rate']:.2%} | targets met "
                        f"{sum(met.values())}/{len(met)}")
        for m in metrics:
            if not met[m]:
                log.warning(f"EVL-101: {r['model']} misses the target for {m} ({r[m]:.4f})")
    log_kv(log, "Gain Over Baseline", f"{gain:.1%} (target >= "
                                      f"{business['model_targets']['baseline_mae_improvement_min']:.0%}): "
                                      f"{'MET' if gain_ok else 'NOT MET'}")
    if not gain_ok:
        log.warning("EVL-102: the selected model does not beat the baseline by the target")

    table = get_path(cfg, "tables") / cfg["evaluation"]["output_table"]
    pd.DataFrame(rows).to_csv(table, index=False, float_format="%.6g")
    log_kv(log, "Metrics Table", table.relative_to(PROJECT_ROOT))
    out = get_path(cfg, "predictions_data") / cfg["evaluation"]["prediction_files"]["test"]
    n = scoring.write_predictions(con, df, out, cfg["ingestion"]["compression"])
    log_kv(log, "Predictions", f"{out.relative_to(PROJECT_ROOT)} ({n:,} rows, "
                               f"{out.stat().st_size / 1024 ** 2:.0f} MB)")
    log_kv(log, "Outputs Status", "COMPLETED")
    return {"results": results, "gain": gain, "gain_ok": gain_ok, "table": table, "predictions": out}


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_08_test", log_file, cfg["logging"]["level"])

    banner(log, "Stage 08 - Test Scoring (Once)", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "features_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Output", get_path(cfg, "predictions_data").relative_to(PROJECT_ROOT))

    ok, out, guard = setup(log, cfg), None, None
    if ok:
        ing = cfg["ingestion"]["duckdb"]
        con = connect(ing["memory_limit"], ing["threads"])
        try:
            df = load(log, cfg, con)
            info = score(log, cfg, df)
            out = evaluate(log, cfg, con, df, info)
            sel = out["results"]["selected"]
            guard = scoring.write_guard(scoring.guard_path(cfg), {
                "model": sel["model"], "test_files": cfg["business"]["data_split"]["test_files"],
                "rows": sel["rows"],
                "metrics": {m: sel[m] for m in cfg["modeling"]["metrics"]},
                "targets_met": sum(sel["met"].values()),
                "gain_over_baseline": out["gain"],
                "baseline_mae": out["results"]["baseline"]["mae"],
                "predictions": out["predictions"].relative_to(PROJECT_ROOT).as_posix(),
                "rule": "The test month is scored once. Do not delete this file to score again."})
        except (duckdb.Error, lgb.basic.LightGBMError, RuntimeError, KeyError, ValueError) as exc:
            log.error(f"EVL-900: {exc}")
            ok = False
        finally:
            con.close()

    stage(log, 5, TOTAL_STAGES, "Summary")
    if guard:
        log_kv(log, "Score-Once Guard", f"{guard.relative_to(PROJECT_ROOT)} written - "
                                        "the test month cannot be scored again")
    log_kv(log, "Summary Status", "COMPLETED")

    sel = out["results"]["selected"] if out else None
    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "TEST TRIPS": f"{sel['rows']:,}" if sel else "-",
        "SELECTED MODEL": sel["model"] if sel else "-",
        "TEST MAE": f"${sel['mae']:.4f}" if sel else "-",
        "TARGETS MET": f"{sum(sel['met'].values())}/{len(sel['met'])}" if sel else "-",
        "GAIN OVER BASELINE": f"{out['gain']:.1%}" if out else "-",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 08 - Error analysis",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
