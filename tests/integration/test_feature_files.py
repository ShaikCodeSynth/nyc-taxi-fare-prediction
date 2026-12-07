"""Integration: the Stage 06 feature files are complete and hold only approved columns."""
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.features.build_features import KEEP, TARGET, feature_columns

CFG = load_config()
STEMS = [Path(f).stem for f in CFG["raw_data"]["expected_files"]]
FILES = {s: get_path(CFG, "features_data") / f"{s}.parquet" for s in STEMS}
SUMMARY = get_path(CFG, "tables") / CFG["features"]["output_table"]
EXPECTED = feature_columns(CFG["features"]) + [TARGET] + KEEP

pytestmark = pytest.mark.skipif(not (SUMMARY.exists() and all(p.exists() for p in FILES.values())),
                                reason="Stage 06 output not found - run the feature engineering first")


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


@pytest.mark.parametrize("stem", STEMS)
def test_columns_are_exactly_the_approved_list(con, stem):
    cols = [c[0] for c in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{FILES[stem].as_posix()}')").fetchall()]
    assert cols == EXPECTED


@pytest.mark.parametrize("stem", STEMS)
def test_rows_equal_stage_04_clean_rows(con, stem):
    clean = pd.read_csv(get_path(CFG, "tables") / CFG["cleaning"]["output_table"])
    expected = int(clean.set_index("source_file").loc[f"{stem}.parquet", "clean_rows"])
    assert con.execute(f"SELECT COUNT(*) FROM read_parquet('{FILES[stem].as_posix()}')"
                       ).fetchone()[0] == expected


def test_source_file_matches_the_month(con):
    for stem, p in FILES.items():
        values = {r[0] for r in con.execute(
            f"SELECT DISTINCT source_file FROM read_parquet('{p.as_posix()}')").fetchall()}
        assert values == {f"{stem}.csv"}


def test_profile_has_every_feature_for_every_split():
    df = pd.read_csv(SUMMARY)
    assert set(df.split) == {"train", "test", "drift"}
    for split, g in df.groupby("split"):
        assert list(g.feature) == feature_columns(CFG["features"]) + [TARGET], split
