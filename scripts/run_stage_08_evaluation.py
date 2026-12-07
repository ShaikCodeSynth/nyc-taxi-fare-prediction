"""Stage 08 - Evaluation: error analysis, explainability and the drift check.

Runs AFTER run_stage_08_test_scoring.py and only reads its saved predictions: the test
month is never scored again here (the score-once guard must exist, EVL-201).

Step 3 - error analysis: errors of both models per segment, on all test trips.
Step 4 - explainability: LightGBM gain importance + SHAP values on a fixed sample.
Step 5 - drift check (D-5): score the drift month (Jan 2015) and compare its MAE with the
         test MAE; the selected model must stay within +20% (Stage 01 target).

Writes reports/tables/stage_08_*.csv, reports/figures/stage_08_*.png,
data/predictions/stage_08_drift_predictions.parquet and logs/stage_08_evaluation.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_08_evaluation.py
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

from nyc_taxi_fare.analysis.eda import register_view, sample_rows  # noqa: E402
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.evaluation import error_analysis as ea  # noqa: E402
from nyc_taxi_fare.evaluation import evaluation_charts as charts  # noqa: E402
from nyc_taxi_fare.evaluation import explain, scoring  # noqa: E402
from nyc_taxi_fare.features.build_features import TARGET, feature_columns  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.modeling import lightgbm_model as lm  # noqa: E402
from nyc_taxi_fare.modeling.metrics import regression_metrics  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 6
LOG_NAME = "stage_08_evaluation.log"
CHUNK_ROWS = 1_000_000
TEST_VIEW = "test_pred"


def _table(cfg: dict, key: str) -> Path:
    return get_path(cfg, "tables") / cfg["evaluation"]["tables"][key]


def _figure(cfg: dict, num: str) -> Path:
    return get_path(cfg, "figures") / f"stage_08_{num}_{cfg['evaluation']['figures'][num]}.png"


def _pred_file(cfg: dict, split: str) -> Path:
    return get_path(cfg, "predictions_data") / cfg["evaluation"]["prediction_files"][split]


def setup(log, cfg: dict) -> dict | None:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    ok = True
    guard = scoring.guard_path(cfg)
    record = None
    if guard.exists():
        record = json.loads(guard.read_text(encoding="utf-8"))
        log_kv(log, "Score-Once Guard", f"{guard.name} present - test scored {record['scored_at']}")
        log_kv(log, "Scored Model", record["model"])
    else:
        log.error("EVL-201: the test month has not been scored - run "
                  "run_stage_08_test_scoring.py first")
        ok = False
    preds = _pred_file(cfg, "test")
    log_kv(log, "Test Predictions", preds.relative_to(PROJECT_ROOT))
    if not preds.exists():
        log.error(f"EVL-202: {preds.name} missing")
        ok = False
    log_kv(log, "Test Month Scored Again", "NO (saved predictions are read)")
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return record if ok else None


def error_analysis(log, cfg: dict, con) -> pd.DataFrame:
    stage(log, 2, TOTAL_STAGES, "Error Analysis (Step 3)")
    n = register_view(con, TEST_VIEW, [_pred_file(cfg, "test")])
    log_kv(log, "Test Trips", f"{n:,}")
    seg = ea.all_segments(con, TEST_VIEW, cfg)
    seg.to_csv(_table(cfg, "segments"), index=False, float_format="%.6g")
    q = ea.error_quantiles(con, TEST_VIEW)
    q.to_csv(_table(cfg, "error_quantiles"), index=False, float_format="%.6g")
    for name, g in seg.groupby("segment", sort=False):
        worst = g.loc[g["mae_selected"].idxmax()]
        best = g.loc[g["mae_selected"].idxmin()]
        log_kv(log, name, f"{len(g)} groups | MAE ${best['mae_selected']:.2f} ({best['value']}) "
                          f"to ${worst['mae_selected']:.2f} ({worst['value']})")
    for _, r in seg[seg.segment.isin(["vendor", "straight_vs_meter", "airport"])].iterrows():
        log_kv(log, f"  {r['value']}", f"{r['trips']:>11,.0f} trips | MAE ${r['mae_selected']:.3f} | "
                                       f"bias ${r['bias_selected']:+.3f} | within $2.50 "
                                       f"{r['within_band_selected']:.1%}")
    sel_q = q[q.model == "selected"].set_index("quantile")["error_usd"]
    log_kv(log, "Error p5 / p50 / p95", f"${sel_q[0.05]:+.2f} / ${sel_q[0.5]:+.2f} / ${sel_q[0.95]:+.2f}")
    log_kv(log, "Tables", f"{_table(cfg, 'segments').name}, {_table(cfg, 'error_quantiles').name}")
    log_kv(log, "Error Analysis Status", "COMPLETED")
    return seg


def explainability(log, cfg: dict, con, record: dict) -> dict:
    stage(log, 3, TOTAL_STAGES, "Explainability (Step 4)")
    ev = cfg["evaluation"]
    sel = json.loads((get_path(cfg, "models") / "selected_model.json").read_text(encoding="utf-8"))
    features = feature_columns(cfg["features"])
    cols = features + [TARGET, "pred_selected", "pred_baseline"]
    chart_sample = sample_rows(con, TEST_VIEW, ev["chart_sample_rows"], ev["random_seed"], cols)
    sample = sample_rows(con, TEST_VIEW, ev["explain_sample_rows"], ev["random_seed"], cols)
    log_kv(log, "Chart Sample", f"{len(chart_sample):,} test trips (seed {ev['random_seed']})")
    log_kv(log, "SHAP Sample", f"{len(sample):,} test trips (seed {ev['random_seed']})")
    out = {"sample": chart_sample, "gain": None, "shap": None}
    if sel["objective"] == "ols":
        log.warning("EVL-301: the selected model is the baseline - no tree explanations")
        return out
    booster = lm.load_model(get_path(cfg, "models").parent / sel["file"])   # as scoring.load_models
    gain = explain.gain_importance(booster)
    gain.to_csv(_table(cfg, "gain_importance"), index=False, float_format="%.6g")
    start = time.perf_counter()
    shap, contrib, base = explain.contributions(booster, sample[features])
    stab = explain.half_sample_stability(contrib, features)
    shap = shap.merge(stab[["feature", "half_a_usd", "half_b_usd", "rank_a", "rank_b"]], on="feature")
    shap.to_csv(_table(cfg, "shap_importance"), index=False, float_format="%.6g")
    log_kv(log, "SHAP Time", f"{time.perf_counter() - start:.1f} s (contributions add up to "
                             "the predictions: checked)")
    top5_same = list(stab.sort_values("rank_a")["feature"][:5]) == \
        list(stab.sort_values("rank_b")["feature"][:5])
    log_kv(log, "SHAP Stability", f"two halves: top-5 order {'SAME' if top5_same else 'DIFFERENT'}"
                                  f" | largest difference ${stab['diff_usd'].max():.3f}")
    if not top5_same:
        log.warning("EVL-302: SHAP top-5 order differs between sample halves - use with care")
    log_kv(log, "SHAP Base Value", f"${base:.2f} (average quote before any feature)")
    for _, r in shap.head(5).iterrows():
        g = gain.set_index("feature").loc[r["feature"], "gain_pct"]
        log_kv(log, f"  {r['feature']}", f"mean |SHAP| ${r['mean_abs_contribution_usd']:.2f} | "
                                         f"gain {g:.1f}%")
    log_kv(log, "Explainability Status", "COMPLETED")
    return {**out, "gain": gain, "shap": shap, "shap_rows": len(sample)}


def drift_check(log, cfg: dict, con) -> pd.DataFrame:
    stage(log, 4, TOTAL_STAGES, "Drift Check (Step 5, D-5)")
    ev, k = cfg["evaluation"], cfg["business"]["kpi_targets"]
    out = _pred_file(cfg, "drift")
    if out.exists():
        log_kv(log, "Drift Predictions", f"{out.name} exists - reused")
        df = con.execute(f"SELECT * FROM read_parquet('{out.as_posix()}')").df()
    else:
        full = scoring.load_scoring_frame(con, cfg, "drift")
        n = min(int(ev["drift_sample_rows"]), len(full))
        df = full.sample(n=n, random_state=ev["random_seed"]).reset_index(drop=True)
        log_kv(log, "Drift Month", f"{', '.join(cfg['business']['data_split']['drift_files'])} "
                                   f"({len(full):,} trips; random sample {n:,}, seed {ev['random_seed']})")
        del full
        x = scoring.model_input(df, cfg)
        for role, (name, predict) in scoring.load_models(cfg).items():
            start = time.perf_counter()

            def progress(done: int, total: int, _s=start) -> None:
                log_kv(log, "  Scored", f"{done:>12,} / {total:,} | {time.perf_counter() - _s:7.0f} s")

            df[scoring.PREDICTION_COLUMNS[role]] = scoring.predict_in_chunks(
                predict, x, CHUNK_ROWS, progress if role == "selected" else None)
            log_kv(log, f"  {role} ({name})", f"scored in {time.perf_counter() - start:.1f} s")
        scoring.write_predictions(con, df, out, cfg["ingestion"]["compression"])
        log_kv(log, "Drift Predictions", out.relative_to(PROJECT_ROOT))

    test = con.execute(f"SELECT fare_amount, pred_selected, pred_baseline FROM {TEST_VIEW}").df()
    rows = []
    for role, col in ea.MODELS.items():
        mt = regression_metrics(test[TARGET], test[col], k["accuracy_band_usd"], k["large_error_usd"])
        md = regression_metrics(df[TARGET], df[col], k["accuracy_band_usd"], k["large_error_usd"])
        inc = md["mae"] / mt["mae"] - 1
        se = float((df[col] - df[TARGET]).abs().std() / len(df) ** 0.5)   # standard error of the drift MAE
        rows.append({"role": role, "rows_test": mt["rows"], "rows_drift": md["rows"],
                     "mae_test": mt["mae"], "mae_drift": md["mae"], "mae_drift_ci95": 1.96 * se,
                     "mae_increase": inc,
                     "within_band_test": mt["within_band_rate"],
                     "within_band_drift": md["within_band_rate"],
                     "limit": ev["drift_mae_increase_max"],
                     "passed": inc <= ev["drift_mae_increase_max"] if role == "selected" else None})
        log_kv(log, role, f"MAE test ${mt['mae']:.4f} | drift ${md['mae']:.4f} "
                          f"(+/- ${1.96 * se:.4f}) | change {inc:+.1%}")
    drift = pd.DataFrame(rows)
    drift.to_csv(_table(cfg, "drift"), index=False, float_format="%.6g")
    sel = drift[drift.role == "selected"].iloc[0]
    verdict = "PASSED" if sel["passed"] else "FAILED"
    log_kv(log, "Drift Check (D-5)", f"{verdict}: {sel['mae_increase']:+.1%} "
                                     f"(limit +{ev['drift_mae_increase_max']:.0%})")
    if not sel["passed"]:
        log.warning("EVL-401: drift above the Stage 01 limit - retraining trigger for Stage 10")
    log_kv(log, "Drift Status", "COMPLETED")
    return drift


def make_charts(log, cfg: dict, seg: pd.DataFrame, exp: dict, drift: pd.DataFrame) -> list[Path]:
    stage(log, 5, TOTAL_STAGES, "Charts")
    band = cfg["business"]["kpi_targets"]["accuracy_band_usd"]
    s = exp["sample"]
    figs = [charts.predicted_vs_actual(s, _figure(cfg, "01")),
            charts.error_distribution(s, band, _figure(cfg, "02")),
            charts.error_by_distance(seg, _figure(cfg, "03")),
            charts.error_by_hour(seg, _figure(cfg, "04")),
            charts.error_by_group(seg, _figure(cfg, "05"))]
    if exp["gain"] is not None:
        figs.append(charts.feature_importance(exp["gain"], exp["shap"], exp["shap_rows"],
                                              _figure(cfg, "06")))
    figs.append(charts.drift_check(drift, cfg["evaluation"]["drift_mae_increase_max"],
                                   _figure(cfg, "07")))
    for f in figs:
        log_kv(log, "Figure", f.relative_to(PROJECT_ROOT))
    log_kv(log, "Charts Status", "COMPLETED")
    return figs


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_08_eval", log_file, cfg["logging"]["level"])

    banner(log, "Stage 08 - Evaluation & Explainability", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "predictions_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Output", "reports\\tables, reports\\figures")

    record = setup(log, cfg)
    ok, drift, figs = record is not None, None, []
    if ok:
        ing = cfg["ingestion"]["duckdb"]
        con = connect(ing["memory_limit"], ing["threads"])
        try:
            seg = error_analysis(log, cfg, con)
            exp = explainability(log, cfg, con, record)
            drift = drift_check(log, cfg, con)
            figs = make_charts(log, cfg, seg, exp, drift)
        except (duckdb.Error, lgb.basic.LightGBMError, RuntimeError, KeyError, ValueError) as exc:
            log.error(f"EVL-900: {exc}")
            ok = False
        finally:
            con.close()

    stage(log, 6, TOTAL_STAGES, "Summary")
    sel = drift[drift.role == "selected"].iloc[0] if drift is not None else None
    log_kv(log, "Summary Status", "COMPLETED")
    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "TEST MAE": f"${sel['mae_test']:.4f}" if sel is not None else "-",
        "DRIFT MAE": f"${sel['mae_drift']:.4f} ({sel['mae_increase']:+.1%})" if sel is not None else "-",
        "DRIFT CHECK (D-5)": ("PASSED" if sel["passed"] else "FAILED") if sel is not None else "-",
        "FIGURES": f"{len(figs)} in reports\\figures",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 09 - Deployment",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
