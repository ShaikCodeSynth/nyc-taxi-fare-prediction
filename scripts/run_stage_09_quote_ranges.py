"""Stage 09 - Quote ranges: the price range shown with every quote.

For each trip group (normal, LGA, EWR) the selected model scores a fixed sample of
VALIDATION-week trips (never the test month). The 10th and 90th percentiles of the
error (quote - fare) give the range: fare is expected between
    quote - p90(error)   and   quote - p10(error)     (about 80% of trips).

Writes models/quote_ranges.json and logs/stage_09_quote_ranges.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_09_quote_ranges.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.evaluation.scoring import load_models  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.modeling.data import load_part  # noqa: E402
from nyc_taxi_fare.serving.quote import trip_group  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

LOG_NAME = "stage_09_quote_ranges.log"
TOTAL_STAGES = 3


def ranges_for(err: pd.Series, groups: pd.Series, q_lo: float, q_hi: float, band: float) -> dict:
    """Offsets per group: range = quote + [low_offset, high_offset]."""
    out = {}
    for g in ("normal", "LGA", "EWR"):
        e = err[groups == g]
        lo_err, hi_err = float(e.quantile(q_lo)), float(e.quantile(q_hi))
        out[g] = {"trips": int(len(e)), "low_offset": -hi_err, "high_offset": -lo_err,
                  "error_p10": lo_err, "error_p90": hi_err,
                  "coverage": float(((-e >= -hi_err) & (-e <= -lo_err)).mean()),
                  "within_band_rate": float((e.abs() <= band).mean())}
    return out


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    dep, ev = cfg["deployment"], cfg["evaluation"]
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_09_ranges", log_file, cfg["logging"]["level"])
    banner(log, "Stage 09 - Quote Ranges", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Source", "validation week (never the test month)")

    stage(log, 1, TOTAL_STAGES, "Load Validation Week")
    ing = cfg["ingestion"]["duckdb"]
    con = connect(ing["memory_limit"], ing["threads"])
    try:
        x, y = load_part(con, cfg, "validation")
    finally:
        con.close()
    rules = dep["rules"]
    keep = (x["haversine_miles"] >= rules["min_straight_miles"]) & \
           (x["haversine_miles"] <= rules["max_straight_miles"])
    x, y = x[keep], y[keep]
    groups = trip_group(x)
    log_kv(log, "Validation Trips", f"{len(x):,} (inside the quote rules)")
    n = dep["range_sample_rows_per_group"]
    parts = [g.sample(n=min(n, len(g)), random_state=ev["random_seed"]).index
             for _, g in x.groupby(groups)]
    idx = np.concatenate(parts)
    xs, ys, gs = x.loc[idx], y.loc[idx], groups.loc[idx]
    for g, c in gs.value_counts().items():
        log_kv(log, f"  {g}", f"{c:,} sampled of {(groups == g).sum():,}")

    stage(log, 2, TOTAL_STAGES, "Score And Measure Ranges")
    name, predict = load_models(cfg)["selected"]
    t = time.perf_counter()
    err = pd.Series(predict(xs) - ys.to_numpy(np.float64), index=xs.index)
    log_kv(log, "Model", f"{name} ({len(xs):,} trips in {time.perf_counter() - t:.1f} s)")
    q_lo, q_hi = dep["range_quantiles"]
    band = cfg["business"]["kpi_targets"]["accuracy_band_usd"]
    out = ranges_for(err, gs, q_lo, q_hi, band)
    for g, r in out.items():
        log_kv(log, g, f"range quote {r['low_offset']:+.2f} to {r['high_offset']:+.2f} USD | "
                       f"covers {r['coverage']:.1%} | within $2.50 {r['within_band_rate']:.1%}")

    stage(log, 3, TOTAL_STAGES, "Write Ranges")
    path = get_path(cfg, "models") / dep["ranges_file"]
    path.write_text(json.dumps({
        "model": name, "source": "validation week " + " to ".join(cfg["modeling"]["validation"].values()),
        "quantiles": [q_lo, q_hi], "seed": ev["random_seed"], "groups": out,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, indent=2), encoding="utf-8")
    log_kv(log, "Ranges File", path.relative_to(PROJECT_ROOT))
    end_banner(log, {"EXECUTION STATUS": "SUCCESS", "GROUPS": ", ".join(out),
                     "DURATION": f"{time.perf_counter() - start:.1f} s",
                     "NEXT PIPELINE": "Stage 09 - Quote API",
                     "LOG FILE": log_file.relative_to(PROJECT_ROOT)})
    close_logger(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
