"""Stage 05 - Exploratory Data Analysis: answer the 6 EDA questions (config.yaml, eda).

Reads data/processed (Stage 04) - training months only, plus Jan 2015 for the
drift question. Every number is computed by DuckDB on the full data and saved as
a table; charts are drawn from a fixed random sample and only illustrate them.

Writes reports/tables/stage_05_*.csv, reports/figures/stage_05_NN_*.png and
logs/stage_05_eda.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_05_eda.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd  # noqa: E402

from nyc_taxi_fare.analysis import eda, eda_charts as charts  # noqa: E402
from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.ingestion.csv_to_parquet import connect  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

TOTAL_STAGES = 5
LOG_NAME = "stage_05_eda.log"
SAMPLE_COLUMNS = ["fare_amount", "trip_distance", "pickup_longitude", "pickup_latitude"]


def save_table(df: pd.DataFrame, cfg: dict, name: str) -> Path:
    out = get_path(cfg, "tables") / f"stage_05_{name}.csv"
    df.to_csv(out, index=False, float_format="%.6g")
    return out


def figure_path(cfg: dict, number: str) -> Path:
    return get_path(cfg, "figures") / f"stage_05_{number}_{cfg['eda']['figures'][number]}.png"


def setup(log, cfg: dict, con) -> bool:
    stage(log, 1, TOTAL_STAGES, "Setup")
    log.info("Setup STARTED")
    train = eda.split_files(cfg, "train_files")
    quar = eda.split_files(cfg, "train_files", "quarantine_data",
                           cfg["cleaning"]["quarantine_suffix"])
    drift = eda.split_files(cfg, "drift_files") + train[:1]       # Jan 2015 vs Jan 2016
    missing = [p.name for p in train + quar + drift if not p.exists()]
    if missing:
        log.error(f"EDA-001: Stage 04 output missing: {missing}")
        log_kv(log, "Setup Status", "FAILED")
        return False

    rows = eda.register_view(con, "train", train)
    summary = pd.read_csv(get_path(cfg, "tables") / cfg["cleaning"]["output_table"])
    expected = int(summary[summary.source_file.isin([p.name for p in train])].clean_rows.sum())
    eda.register_view(con, "train_quarantine", quar)
    eda.register_view(con, "drift", drift)
    log_kv(log, "Training Files", ", ".join(p.stem for p in train))
    log_kv(log, "Held Out (unseen)", ", ".join(Path(f).stem for f in
                                              cfg["business"]["data_split"]["test_files"]))
    log_kv(log, "Training Rows", f"{rows:,}")
    log_kv(log, "Rows From Stage 04", f"{expected:,}")
    ok = rows == expected
    if not ok:
        log.error(f"EDA-002: training rows {rows:,} differ from Stage 04 ({expected:,})")
    log_kv(log, "Setup Status", "COMPLETED" if ok else "FAILED")
    return ok


def build_tables(log, cfg: dict, con) -> dict[str, pd.DataFrame]:
    """Every EDA number, on the full training data."""
    stage(log, 2, TOTAL_STAGES, "Tables (Full Training Data)")
    log.info("Tables STARTED")
    q = cfg["eda"]["questions"]
    t = {
        "fare_by_distance": eda.fare_by_distance(con, "train"),
        "fare_correlations": eda.fare_correlations(con, "train"),
        "fare_by_time": eda.fare_by_time(con, "train"),
        "airport_trips": eda.airport_trips(con, "train", cfg["eda"]["airports"]),
        "fare_by_passengers": eda.fare_by_passengers(con, "train"),
        "drift_compare": eda.drift_compare(con, "drift"),
        "quarantine_by_hour": eda.quarantine_by_group(
            con, "train", "train_quarantine", "hour(tpep_pickup_datetime)", "hour"),
        "quarantine_by_vendor": eda.quarantine_by_group(
            con, "train", "train_quarantine", "VendorID", "vendor"),
    }
    for name, df in t.items():
        save_table(df, cfg, name)

    c = t["fare_correlations"].iloc[0]
    section(log, "Q1 " + q["Q1"].split("->")[0].strip())
    log_kv(log, "corr(fare, distance)", f"{c.corr_fare_distance:.3f}")
    log_kv(log, "corr(fare, duration)", f"{c.corr_fare_duration:.3f}")
    log_kv(log, "Linear Fit", f"${c.usd_intercept:.2f} + ${c.usd_per_mile_slope:.2f} per mile")

    section(log, "Q2 " + q["Q2"].split("->")[0].strip())
    ft = t["fare_by_time"]
    by_hour = ft.groupby("hour").apply(
        lambda g: (g.fare_per_mile_median * g.trips).sum() / g.trips.sum(), include_groups=False)
    log_kv(log, "Cheapest Hour", f"{by_hour.idxmin()}:00  ${by_hour.min():.2f} per mile")
    log_kv(log, "Dearest Hour", f"{by_hour.idxmax()}:00  ${by_hour.max():.2f} per mile")

    section(log, "Q3 " + q["Q3"].split("->")[0].strip())
    for _, r in t["airport_trips"].iterrows():
        if r.airport != "none":
            log_kv(log, f"{r.airport} {r.direction}",
                   f"{int(r.trips):>8,} trips | median ${r.fare_median:.2f} | "
                   f"$52: {r.fare_52_pct:.1f}%")

    section(log, "Q4 " + q["Q4"].split("->")[0].strip())
    p = t["fare_by_passengers"]
    log_kv(log, "Fare Per Mile Range", f"${p.fare_per_mile_median.min():.2f} - "
                                       f"${p.fare_per_mile_median.max():.2f} (1-6 passengers)")

    section(log, "Q5 " + q["Q5"].split("->")[0].strip())
    for _, r in t["drift_compare"].iterrows():
        log_kv(log, Path(r.source_file).stem[-7:],
               f"median fare ${r.fare_median:.2f} | per mile ${r.fare_per_mile_median:.2f} | "
               f"speed {r.speed_mph_median:.1f} mph")

    section(log, "Q6 " + q["Q6"].split("->")[0].strip())
    h = t["quarantine_by_hour"]
    log_kv(log, "GPS Removed By Hour", f"{h.gps_removed_pct.min():.2f}% - "
                                       f"{h.gps_removed_pct.max():.2f}%")
    v = t["quarantine_by_vendor"]
    for _, r in v.iterrows():
        log_kv(log, f"Vendor {int(r.vendor)}", f"quarantined {r.quarantine_pct:.2f}% | "
                                               f"GPS {r.gps_removed_pct:.2f}%")
    # a vendor losing more than twice the GPS share of another is a sampling bias
    worst, best = v.loc[v.gps_removed_pct.idxmax()], v.loc[v.gps_removed_pct.idxmin()]
    if worst.gps_removed_pct > 2 * best.gps_removed_pct:
        log.warning(f"EDA-101: Vendor {int(worst.vendor)} lost {worst.gps_removed_pct:.2f}% of "
                    f"rows to GPS errors vs {best.gps_removed_pct:.2f}% for Vendor "
                    f"{int(best.vendor)} - clean data under-represents it (risk R-1)")

    log_kv(log, "Tables Written", len(t))
    log_kv(log, "Tables Status", "COMPLETED")
    return t


def draw_charts(log, cfg: dict, con, t: dict[str, pd.DataFrame]) -> int:
    stage(log, 3, TOTAL_STAGES, "Sample And Charts")
    log.info("Charts STARTED")
    e = cfg["eda"]
    start = time.perf_counter()
    sample = eda.sample_rows(con, "train", e["sample_rows"], e["random_seed"], SAMPLE_COLUMNS)
    log_kv(log, "Sample", f"{len(sample):,} rows, seed {e['random_seed']} "
                          f"({time.perf_counter() - start:.1f} s)")
    drift_samples = {}
    for f in eda.split_files(cfg, "drift_files") + eda.split_files(cfg, "train_files")[:1]:
        eda.register_view(con, "one_month", [f])
        drift_samples[f.stem[-7:]] = eda.sample_rows(con, "one_month", e["sample_rows"] // 4,
                                                     e["random_seed"], SAMPLE_COLUMNS)

    c = t["fare_correlations"].iloc[0]
    median_fare = con.execute("SELECT median(fare_amount) FROM train").fetchone()[0]
    made = [
        charts.fare_distribution(sample, median_fare, figure_path(cfg, "01")),
        charts.fare_vs_distance(sample, c.usd_per_mile_slope, c.usd_intercept,
                                c.corr_fare_distance, figure_path(cfg, "02")),
        charts.fare_per_mile_by_hour(t["fare_by_time"], figure_path(cfg, "03")),
        charts.trips_and_fare_by_weekday(t["fare_by_time"], figure_path(cfg, "04")),
        charts.airport_fares(t["airport_trips"], figure_path(cfg, "05")),
        charts.fare_by_passenger_count(t["fare_by_passengers"], figure_path(cfg, "06")),
        charts.drift_2015_vs_2016(drift_samples, figure_path(cfg, "07")),
        charts.quarantine_share_by_hour(t["quarantine_by_hour"], t["quarantine_by_vendor"],
                                        figure_path(cfg, "08")),
        charts.pickup_density_map(sample, e["airports"], cfg["data_quality"]["nyc_bounds"],
                                  figure_path(cfg, "09")),
    ]
    for p in made:
        log_kv(log, "  Figure", p.name)
    log_kv(log, "Charts Written", len(made))
    log_kv(log, "Charts Status", "COMPLETED")
    return len(made)


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_05", log_file, cfg["logging"]["level"])

    banner(log, "Stage 05 - Exploratory Data Analysis", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Project", cfg["project"]["name"])
    log_kv(log, "Project Version", cfg["project"]["version"])
    log_kv(log, "Source", get_path(cfg, "processed_data").relative_to(PROJECT_ROOT))
    log_kv(log, "Mode", "READ ONLY - training months only")

    ing = cfg["ingestion"]["duckdb"]
    con = connect(ing["memory_limit"], ing["threads"])
    ok, n_tables, n_charts = False, 0, 0
    try:
        ok = setup(log, cfg, con)
        if ok:
            tables = build_tables(log, cfg, con)
            n_tables = len(tables)
            n_charts = draw_charts(log, cfg, con, tables)
    finally:
        con.close()

    stage(log, 4, TOTAL_STAGES, "Decisions For Later Stages")
    for qid, text in cfg["eda"]["questions"].items():
        log_kv(log, qid, text.split("->")[1].strip())
    stage(log, 5, TOTAL_STAGES, "Summary")
    log_kv(log, "Summary Status", "COMPLETED")

    end_banner(log, {
        "EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
        "QUESTIONS ANSWERED": f"{len(cfg['eda']['questions']) if ok else 0}/"
                              f"{len(cfg['eda']['questions'])}",
        "TABLES": f"{n_tables} in reports\\tables",
        "CHARTS": f"{n_charts} in reports\\figures",
        "DURATION": f"{time.perf_counter() - start:.1f} s",
        "NEXT PIPELINE": "Stage 06 - Feature Engineering",
        "LOG FILE": log_file.relative_to(PROJECT_ROOT),
    })
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
