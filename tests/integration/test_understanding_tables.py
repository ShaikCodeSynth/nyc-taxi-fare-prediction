"""Integration: the Stage 03 result tables exist and agree with Stage 02."""
import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config

CFG = load_config()
TABLES = get_path(CFG, "tables")
NAMES = CFG["understanding"]["output_tables"]
PATHS = {k: TABLES / v for k, v in NAMES.items()}
STAGE_02 = TABLES / "stage_02_ingestion_summary.csv"
TOTAL_ROWS = int(pd.read_csv(STAGE_02)["parquet_rows"].sum()) if STAGE_02.exists() else None

pytestmark = pytest.mark.skipif(not all(p.exists() for p in PATHS.values()),
                                reason="Stage 03 tables not found - run the data understanding first")


def test_every_column_is_profiled_once():
    u = CFG["understanding"]
    numeric = set(pd.read_csv(PATHS["column_profile"])["column"])
    categorical = set(pd.read_csv(PATHS["value_counts"])["column"])
    dates = set(pd.read_csv(PATHS["datetime_profile"])["column"])
    assert numeric == set(u["numeric_columns"])
    assert categorical == set(u["categorical_columns"])
    assert dates == set(u["datetime_columns"])


def test_quality_table_covers_all_rows_from_stage_02():
    v = pd.read_csv(PATHS["quality_rules"])
    assert set(v.loc[v.scope == "ALL", "rows"]) == {TOTAL_ROWS}


def test_any_is_at_least_the_largest_single_rule_and_at_most_their_sum():
    v = pd.read_csv(PATHS["quality_rules"])
    a = v[v.scope == "ALL"].set_index("rule_id")["violations"]
    singles = a.drop("ANY")
    assert singles.max() <= a["ANY"] <= singles.sum()


def test_value_count_percentages_add_up_to_100():
    vc = pd.read_csv(PATHS["value_counts"])
    sums = vc[vc.scope == "ALL"].groupby("column")["pct"].sum()
    # the CSV keeps 6 significant digits, so the saved values carry tiny rounding
    assert all(abs(s - 100) < 1e-3 for s in sums), sums.to_dict()
