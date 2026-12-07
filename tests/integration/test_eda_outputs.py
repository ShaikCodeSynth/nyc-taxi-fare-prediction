"""Integration: the Stage 05 tables and charts exist and agree with Stage 04."""
import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config

CFG = load_config()
TABLES = get_path(CFG, "tables")
FIGURES = [get_path(CFG, "figures") / f"stage_05_{n}_{name}.png"
           for n, name in CFG["eda"]["figures"].items()]
TABLE_NAMES = ["fare_by_distance", "fare_correlations", "fare_by_time", "airport_trips",
               "fare_by_passengers", "drift_compare", "quarantine_by_hour", "quarantine_by_vendor"]
PATHS = {n: TABLES / f"stage_05_{n}.csv" for n in TABLE_NAMES}

pytestmark = pytest.mark.skipif(not all(p.exists() for p in [*PATHS.values(), *FIGURES]),
                                reason="Stage 05 output not found - run the EDA first")


def _train_counts() -> tuple[int, int]:
    s = pd.read_csv(TABLES / CFG["cleaning"]["output_table"])
    train = [f.replace(".csv", ".parquet") for f in CFG["business"]["data_split"]["train_files"]]
    s = s[s.source_file.isin(train)]
    return int(s.clean_rows.sum()), int(s.quarantine_rows.sum())


def test_all_figures_are_png_files():
    assert all(p.read_bytes()[:4] == b"\x89PNG" for p in FIGURES)


@pytest.mark.parametrize("name", ["fare_by_distance", "fare_by_time", "fare_by_passengers"])
def test_tables_cover_every_training_trip(name):
    assert int(pd.read_csv(PATHS[name])["trips"].sum()) == _train_counts()[0]


def test_quarantine_tables_cover_clean_plus_quarantined_rows():
    clean, quar = _train_counts()
    for name in ("quarantine_by_hour", "quarantine_by_vendor"):
        df = pd.read_csv(PATHS[name])
        assert (int(df["rows"].sum()), int(df["quarantined"].sum())) == (clean + quar, quar)


def test_drift_table_compares_jan_2015_with_jan_2016_only():
    files = set(pd.read_csv(PATHS["drift_compare"])["source_file"])
    assert files == {"yellow_tripdata_2015-01.csv", "yellow_tripdata_2016-01.csv"}


def test_test_month_never_appears_in_eda_tables():
    held_out = CFG["business"]["data_split"]["test_files"][0]
    for p in PATHS.values():
        assert held_out not in p.read_text(encoding="utf-8")
