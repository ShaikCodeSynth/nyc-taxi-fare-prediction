"""Stage 07 - Modeling: train the baseline and the LightGBM models on all fit data.

Every model trains on the 'fit' part (training months before the validation week)
and is scored on the validation week (config.yaml, modeling.validation). LightGBM
stops early on validation MAE. The test month is never read here (Stage 08).

Writes models/<model>.(json|txt), models/selected_model.json,
reports/tables/stage_07_model_comparison.csv and logs/stage_07_model_training.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_07_model_training.py
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402
import lightgbm as lgb  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.features.build_features import feature_columns  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.modeling import lightgbm_model as lm  # noqa: E402
from nyc_taxi_fare.modeling.baseline import LinearBaseline  # noqa: E402
from nyc_taxi_fare.modeling.data import load_part, source_files  # noqa: E402
from nyc_taxi_fare.modeling.metrics import check_targets, regression_metrics  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 5
LOG_NAME = "stage_07_model_training.log"
BASELINE = "baseline_linear"
SELECTED_FILE = "selected_model.json"
VERIFY_TOLERANCE = 1e-6          # reloaded model's validation MAE must match training's


def model_plan(cfg: dict) -> list[tuple[str, str | None, Path]]:
    """(model name, LightGBM objective or None for the baseline, output file)."""
    models = get_path(cfg, "models")
    out = [(BASELINE, None, models / f"{BASELINE}.json")]
    for obj in cfg["modeling"]["lightgbm"]["objectives"]:
        out.append((f"lightgbm_{obj}", obj, models / f"lightgbm_{obj}.txt"))
    return out


def _train_in_child(name: str, objective: str | None, out: Path, cfg: dict) -> dict:
    """Runs in a fresh process (Stage 04 lesson): load data, train, save, score."""
    start = time.perf_counter()
    ing, mc = cfg["ingestion"]["duckdb"], cfg["modeling"]
    con = connect(ing["memory_limit"], ing["threads"])
    try:
        x_fit, y_fit = load_part(con, cfg, "fit")
        x_val, y_val = load_part(con, cfg, "validation")
    finally:
        con.close()
    load_secs = time.perf_counter() - start

    def report(trees: int, mae: float) -> None:
        print(f"    {name}: {trees:>6,} trees | validation MAE ${mae:.4f} | "
              f"{time.perf_counter() - start:7.0f} s", flush=True)

    if objective is None:
        model = LinearBaseline(mc["baseline"]["feature"]).fit(x_fit, y_fit)
        model.save(out)
        pred, trees = model.predict(x_val), 0
    else:
        r = lm.train_lightgbm(x_fit, y_fit, x_val, y_val, mc["lightgbm"]["params"], objective,
                              mc["random_seed"], progress=report)
        lm.save_model(r.booster, out)
        pred, trees = lm.predict(r.booster, x_val), r.best_iteration
    return {"model": name, "objective": objective or "ols", "file": out,
            "rows_fit": len(x_fit), "rows_validation": len(x_val), "trees": trees,
            "load_seconds": load_secs, "train_seconds": time.perf_counter() - start - load_secs,
            **regression_metrics(y_val, pred)}


def setup(log, cfg: dict) -> bool:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    ok = True
    status = cfg["features"]["status"]
    log_kv(log, "Feature Set Status", status)
    if status != "approved":
        log.error(f"MOD-001: features.status is '{status}', must be 'approved'")
        ok = False
    files = source_files(cfg, "fit")
    missing = [Path(f).name for f in files if not Path(f).exists()]
    log_kv(log, "Training Files", f"{len(files) - len(missing)}/{len(files)}")
    if missing:
        log.error(f"MOD-002: Stage 06 output missing: {missing}")
        ok = False
    test_names = {Path(f).stem for f in cfg["business"]["data_split"]["test_files"]}
    if test_names & {Path(f).stem for f in files}:
        log.error("MOD-003: a test-month file is in the training files")
        ok = False
    log_kv(log, "Test Month Read", "NO (held out for Stage 08)")
    bad = set(cfg["modeling"]["lightgbm"]["objectives"]) - set(lm.OBJECTIVES)
    if bad:
        log.error(f"MOD-004: unknown objectives {sorted(bad)}; allowed {lm.OBJECTIVES}")
        ok = False
    v = cfg["modeling"]["validation"]
    log_kv(log, "Validation Week", f"{v['start_date']} to {v['end_date']}")
    log_kv(log, "Features", len(feature_columns(cfg["features"])))
    log_kv(log, "Models", ", ".join(n for n, _, _ in model_plan(cfg)))
    params = cfg["modeling"]["lightgbm"]["params"]
    log_kv(log, "LightGBM Params", ", ".join(f"{k}={v}" for k, v in params.items()))
    log_kv(log, "LightGBM Version", lgb.__version__)
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok


def train_all(log, cfg: dict) -> list[dict]:
    stage(log, 2, TOTAL_STAGES, "Train Models")
    log.info("Training STARTED")
    results = []
    plan = model_plan(cfg)
    for n, (name, objective, out) in enumerate(plan, start=1):
        log_kv(log, f"Model {n}/{len(plan)}", f"{name} (objective: {objective or 'ols'})")
        with ProcessPoolExecutor(max_workers=1, max_tasks_per_child=1) as pool:
            r = pool.submit(_train_in_child, name, objective, out, cfg).result()
        log_kv(log, "  Rows Fit / Val", f"{r['rows_fit']:,} / {r['rows_validation']:,}")
        if objective:
            log_kv(log, "  Best Trees", f"{r['trees']:,}")
        log_kv(log, "  Validation MAE", f"${r['mae']:.4f}")
        log_kv(log, "  Load / Train Time", f"{r['load_seconds']:.1f} s / {r['train_seconds']:.1f} s")
        log_kv(log, "  Saved", out.relative_to(PROJECT_ROOT))
        results.append(r)
    log_kv(log, "Training Status", "COMPLETED")
    return results


def verify(log, cfg: dict, results: list[dict]) -> bool:
    """Reload every saved model and re-score it: same features, same validation MAE."""
    stage(log, 3, TOTAL_STAGES, "Verification")
    log.info("Verification STARTED")
    ing = cfg["ingestion"]["duckdb"]
    con = connect(ing["memory_limit"], ing["threads"])
    try:
        x_val, y_val = load_part(con, cfg, "validation")
    finally:
        con.close()
    features = feature_columns(cfg["features"])
    ok = True
    for r in results:
        if r["objective"] == "ols":
            model = LinearBaseline.load(r["file"])
            pred, feats_ok = model.predict(x_val), model.feature in features
        else:
            booster = lm.load_model(r["file"])
            pred, feats_ok = booster.predict(x_val), booster.feature_name() == features
        mae = regression_metrics(y_val, pred)["mae"]
        mae_ok = abs(mae - r["mae"]) <= VERIFY_TOLERANCE
        log_kv(log, r["model"], f"reloaded: OK | features: {'OK' if feats_ok else 'WRONG'} | "
                                f"MAE ${mae:.4f} = trained: {'YES' if mae_ok else 'NO'}")
        if not feats_ok:
            log.error(f"VER-001: {r['file'].name} features differ from the approved feature set")
        if not mae_ok:
            log.error(f"VER-002: {r['file'].name} reloaded MAE {mae:.6f} != trained {r['mae']:.6f}")
        ok &= feats_ok and mae_ok
    log_kv(log, "Verification Status", "COMPLETED" if ok else "FAILED")
    return ok


def compare_and_select(log, cfg: dict, results: list[dict]) -> dict:
    """Comparison table + the selected model (lowest validation MAE)."""
    stage(log, 4, TOTAL_STAGES, "Comparison And Selection")
    metrics = cfg["modeling"]["metrics"]
    by = cfg["modeling"]["lightgbm"]["selection_metric"]
    rows = []
    for r in results:
        met = check_targets(r, cfg["business"])
        rows.append({**{k: r[k] for k in ("model", "objective", "rows_fit", "rows_validation",
                                          "trees", "train_seconds")},
                     **{m: r[m] for m in metrics},
                     **{f"met_{m}": met[m] for m in metrics},
                     "targets_met": sum(met.values())})
        log_kv(log, r["model"], f"MAE ${r['mae']:.4f} | RMSE ${r['rmse']:.4f} | "
                                f"within $2.50 {r['within_band_rate']:.2%} | "
                                f"targets met {sum(met.values())}/{len(met)}")
    df = pd.DataFrame(rows)
    best = df.loc[df[by].idxmin()]
    df["selected"] = df["model"] == best["model"]
    out = get_path(cfg, "tables") / cfg["modeling"]["output_table"]
    df.to_csv(out, index=False, float_format="%.6g")
    log_kv(log, "Table", out.relative_to(PROJECT_ROOT))

    chosen = next(r for r in results if r["model"] == best["model"])
    if best["targets_met"] < len(metrics):
        log.warning(f"MOD-101: selected model {best['model']} meets only "
                    f"{best['targets_met']}/{len(metrics)} targets")
    record = {"model": chosen["model"], "objective": chosen["objective"],
              "file": chosen["file"].relative_to(PROJECT_ROOT).as_posix(),
              "trees": int(chosen["trees"]), "selected_by": f"lowest validation {by}",
              "validation": cfg["modeling"]["validation"],
              "validation_metrics": {m: chosen[m] for m in ["rows"] + metrics},
              "features": feature_columns(cfg["features"]),
              "lightgbm_version": lgb.__version__,
              "selected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    sel = get_path(cfg, "models") / SELECTED_FILE
    sel.write_text(json.dumps(record, indent=2), encoding="utf-8")
    log_kv(log, "Selected Model", f"{chosen['model']} (lowest validation {by})")
    log_kv(log, "Selection Record", sel.relative_to(PROJECT_ROOT))
    log_kv(log, "Selection Status", "COMPLETED")
    return record


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_07", log_file, cfg["logging"]["level"])

    banner(log, "Stage 07 - Modeling", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "features_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Output", get_path(cfg, "models").relative_to(PROJECT_ROOT))

    ok, results, record = setup(log, cfg), [], None
    if ok:
        try:
            results = train_all(log, cfg)
            ok = verify(log, cfg, results)
            if ok:
                record = compare_and_select(log, cfg, results)
        except (duckdb.Error, lgb.basic.LightGBMError, RuntimeError, KeyError, ValueError) as exc:
            log.error(f"MOD-900: {exc}")
            ok = False

    stage(log, 5, TOTAL_STAGES, "Summary")
    for r in results:
        log_kv(log, r["model"], f"MAE ${r['mae']:.4f} | {r['train_seconds']:.0f} s")
    log_kv(log, "Summary Status", "COMPLETED")

    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "MODELS TRAINED": f"{len(results)} in models",
        "SELECTED MODEL": record["model"] if record else "NONE",
        "VALIDATION MAE": f"${record['validation_metrics']['mae']:.4f}" if record else "-",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 08 - Evaluation",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
