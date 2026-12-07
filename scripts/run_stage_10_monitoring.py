"""Stage 10 - Monitoring: compare a new month with the reference month.

Reads only saved predictions (Stage 08); nothing is scored again. The reference month is
the Stage 08 test month (March 2016); the example new month is January 2015.

Checks (config.yaml, monitoring): input drift (PSI), accuracy against the Stage 01 targets,
price-range coverage (Stage 09 ranges) and the share of no-quote trips. Each check gets a
level (ok / warning / alert); the month gets a decision from the retrain rule.

Writes reports/tables/stage_10_*.csv, reports/figures/stage_10_*.png and
logs/stage_10_monitoring.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_10_monitoring.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nyc_taxi_fare.analysis.eda import sample_rows  # noqa: E402
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.monitoring import drift as mon  # noqa: E402
from nyc_taxi_fare.monitoring import monitoring_charts as charts  # noqa: E402
from nyc_taxi_fare.serving.quote import load_ranges  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 6
ACC_LABELS = {"mae_increase": "MAE change", "within_band_rate": "Within $2.50",
              "large_over_estimate_rate": "Over-quote > $5", "large_under_estimate_rate": "Under-quote > $5",
              "group_within_band_drop": "Within $2.50"}
LOG_NAME = "stage_10_monitoring.log"


def month_label(cfg: dict, split: str) -> str:
    key = {"test": "test_files", "drift": "drift_files"}[split]
    stem = Path(cfg["business"]["data_split"][key][0]).stem          # yellow_tripdata_2016-03
    return datetime.strptime(stem.rsplit("_", 1)[1], "%Y-%m").strftime("%B %Y")


def load_month(cfg: dict, split: str, rows: int | None) -> pd.DataFrame:
    """All trips (rows=None) or a fixed random sample, with only the columns the checks use."""
    m = cfg["monitoring"]
    path = get_path(cfg, "predictions_data") / cfg["evaluation"]["prediction_files"][split]
    if not path.exists():
        raise FileNotFoundError(f"MON-001: predictions not found: {path} (run Stage 08)")
    airports = cfg["features"]["model_features"]["airports"]
    cols = [f for f in m["input_drift"]["features"] if f != "trip_group"] + airports + \
        ["fare_amount", "pred_selected"]
    con = duckdb.connect()
    try:
        con.execute(f"CREATE VIEW p AS SELECT * FROM read_parquet('{path.as_posix()}')")
        df = (con.execute(f"SELECT {', '.join(cols)} FROM p").df() if rows is None
              else sample_rows(con, "p", rows, m["random_seed"], cols))
    finally:
        con.close()
    df["trip_group"] = mon.monitor_group(df).astype("category")
    df["range_group"] = mon.range_group(df).astype("category")
    return df


def input_shares(ref: pd.DataFrame, cur: pd.DataFrame, mon_cfg: dict) -> pd.DataFrame:
    rows = []
    for feature, spec in mon_cfg["input_drift"]["features"].items():
        if spec["kind"] == "quantile":
            edges = mon.quantile_edges(ref[feature], spec["bins"])
            r, c = mon.shares(ref[feature], edges), mon.shares(cur[feature], edges)
            bounds = [float("-inf"), *edges, float("inf")]
            names = [f"{lo:.2f} - {hi:.2f}" if i not in (0, len(edges)) else
                     (f"< {hi:.2f}" if i == 0 else f">= {lo:.2f}")
                     for i, (lo, hi) in enumerate(zip(bounds[:-1], bounds[1:]))]
        else:
            names = sorted(set(ref[feature]) | set(cur[feature]), key=str)
            r, c = mon.shares(ref[feature], categories=names), mon.shares(cur[feature], categories=names)
        rows += [{"feature": feature, "bin": str(n), "share_reference": float(a), "share_current": float(b)}
                 for n, a, b in zip(names, r, c)]
    return pd.DataFrame(rows)


def group_rates(ref: pd.DataFrame, cur: pd.DataFrame, band: float) -> pd.DataFrame:
    rows = []
    for g in mon.MONITOR_GROUPS:
        r, c = ref[ref.trip_group == g], cur[cur.trip_group == g]
        rows.append({"group": g, "trips_reference": len(r), "trips_current": len(c),
                     "rate_reference": float(((r.pred_selected - r.fare_amount).abs() <= band).mean()),
                     "rate_current": float(((c.pred_selected - c.fare_amount).abs() <= band).mean())})
    return pd.DataFrame(rows)


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    m = cfg["monitoring"]
    tables, figures = get_path(cfg, "tables"), get_path(cfg, "figures")
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_10_monitoring", log_file, cfg["logging"]["level"])
    ref_label, cur_label = month_label(cfg, m["reference"]), month_label(cfg, m["example_month"])
    banner(log, "Stage 10 - Model Monitoring", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Reference Month", f"{ref_label} (Stage 08 test month)")
    log_kv(log, "New Month", f"{cur_label} (example)")
    log_kv(log, "Plan Status", m["status"])
    ok = True
    try:
        stage(log, 1, TOTAL_STAGES, "Load Saved Predictions")
        ref = load_month(cfg, m["reference"], m["reference_sample_rows"])
        cur = load_month(cfg, m["example_month"], m["sample_rows"])
        log_kv(log, "Reference Trips", f"{len(ref):,} (all trips)" if m["reference_sample_rows"] is None
               else f"{len(ref):,} (fixed random sample, seed {m['random_seed']})")
        log_kv(log, "New Month Trips", f"{len(cur):,} (fixed random sample, seed {m['random_seed']})")
        ranges_path = get_path(cfg, "models") / cfg["deployment"]["ranges_file"]
        if not ranges_path.exists():
            raise FileNotFoundError(f"MON-002: price ranges not found: {ranges_path} (run Stage 09)")
        ranges = load_ranges(ranges_path)

        stage(log, 2, TOTAL_STAGES, "Input Drift (PSI)")
        checks = mon.input_drift_checks(ref, cur, m)
        for c in checks:
            log_kv(log, c["scope"], f"PSI {c['value']:.4f} -> {c['level'].upper()}")
        shares = input_shares(ref, cur, m)

        stage(log, 3, TOTAL_STAGES, "Accuracy")
        acc = mon.accuracy_checks(ref, cur, cfg)
        checks += acc
        for c in acc:
            if c["check"] == "mae_increase":
                txt = f"{c['value']:+.1%} vs reference"
            elif c["check"] == "group_within_band_drop":
                txt = f"{c['reference'] - c['value']:.1%} vs {c['reference']:.1%} (drop {c['value'] * 100:+.1f} points)"
            else:
                txt = f"{c['value']:.2%} (reference {c['reference']:.2%})"
            log_kv(log, ACC_LABELS.get(c["check"], c["check"]) + ("" if c["scope"] == "all" else f" {c['scope']}"),
                   f"{txt} -> {c['level'].upper()}")

        stage(log, 4, TOTAL_STAGES, "Price Ranges and Operations")
        rng = mon.range_checks(cur, ranges, m)
        ref_cov = mon.range_coverage(ref.fare_amount, ref.pred_selected, ref.range_group, ranges)
        for c in rng:
            c["reference"] = float(ref_cov[c["scope"]])        # reference month coverage, for the chart
            log_kv(log, f"range {c['scope']}", f"{c['value']:.1%} inside (reference {c['reference']:.1%}) "
                                                f"-> {c['level'].upper()}")
        ops = mon.operations_checks(ref, cur, cfg)
        for c in ops:
            log_kv(log, "no-quote share", f"{c['value']:.4%} (reference {c['reference']:.4%}) -> "
                                          f"{c['level'].upper()}")
        checks += rng + ops

        stage(log, 5, TOTAL_STAGES, "Tables and Charts")
        df = pd.DataFrame(checks)
        df.insert(0, "month", cur_label)
        df.insert(1, "reference_month", ref_label)
        df.to_csv(tables / m["tables"]["checks"], index=False, float_format="%.6g")
        shares.to_csv(tables / m["tables"]["input_shares"], index=False, float_format="%.6g")
        log_kv(log, "Tables", f"{m['tables']['checks']}, {m['tables']['input_shares']}")

        labels = (f"{ref_label} (reference)", f"{cur_label} (new month)")
        sub = (f"{cur_label}: fixed random sample of {len(cur):,} trips; "
               f"{ref_label}: all {len(ref):,} trips")

        def fig(num):
            return figures / f"stage_10_{num}_{m['figures'][num]}.png"

        d = m["input_drift"]
        psi = df[df.check == "input_psi"]
        moved = psi[psi.level != mon.OK]
        t1 = (f"Inputs are stable: every PSI is below the {d['psi_warning']} warning level" if moved.empty
              else f"Input drift in {len(moved)} of {len(psi)} inputs: "
                   + ", ".join(charts.FEATURE_LABELS[f] for f in moved.scope))
        charts.input_drift(df, d["psi_warning"], d["psi_alert"], t1, sub, fig("01"))

        rates = group_rates(ref, cur, cfg["business"]["kpi_targets"]["accuracy_band_usd"])
        drops = df[(df.check == "group_within_band_drop") & (df.level != mon.OK)]
        t2 = ("Accuracy held in every trip group" if drops.empty
              else "Accuracy dropped for " + ", ".join(drops.scope) + " trips")
        charts.accuracy_by_group(rates, cfg["business"]["kpi_targets"]["accuracy_rate_min"], labels, t2,
                                 sub, fig("02"))

        rng = sorted(rng, key=lambda c: ["normal", "LGA", "EWR"].index(c["scope"]))
        cov = pd.DataFrame({"group": [c["scope"] for c in rng],
                            "coverage_reference": [c["reference"] for c in rng],
                            "coverage_current": [c["value"] for c in rng]})
        low = cov[cov.coverage_current < m["price_ranges"]["coverage_warning_min"]]
        t3 = (f"The price ranges still hold: {cov.coverage_current.min():.0%} - "
              f"{cov.coverage_current.max():.0%} of meter fares fall inside" if low.empty
              else "Price ranges too narrow for " + ", ".join(low.group) + " trips")
        charts.range_coverage(cov, m["price_ranges"]["coverage_expected"],
                              m["price_ranges"]["coverage_warning_min"], labels, t3,
                              sub + "; JFK trips use the normal range", fig("03"))
        log_kv(log, "Figures", ", ".join(fig(n).name for n in m["figures"]))

        stage(log, 6, TOTAL_STAGES, "Decision")
        counts = df.level.value_counts()
        log_kv(log, "Checks", f"{len(df)} | ok {counts.get(mon.OK, 0)} | warning {counts.get(mon.WARNING, 0)} "
                              f"| alert {counts.get(mon.ALERT, 0)}")
        for r in df[df.level != mon.OK].itertuples():
            log.warning(f"{r.level.upper()}: {r.check} ({r.scope}) = {r.value:.4g}; limit {r.limit}")
        verdict = mon.decision(df.level, m)
        log_kv(log, "Decision", verdict)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        log.error(f"MON-900: {exc}" if not str(exc).startswith("MON-") else str(exc))
        ok, verdict = False, "-"

    end_banner(log, {"EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
                     "DECISION": verdict,
                     "DURATION": f"{time.perf_counter() - start:.1f} s",
                     "NEXT PIPELINE": "Stage 10 - Final report",
                     "LOG FILE": log_file.relative_to(PROJECT_ROOT)})
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
