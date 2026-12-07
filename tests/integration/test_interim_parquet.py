"""Integration: the real Parquet files written by Stage 02 are complete and consistent."""
import csv

import duckdb
import pytest

from nyc_taxi_fare.config import get_path, load_config

CFG = load_config()
INTERIM = get_path(CFG, "interim_data")
SUMMARY = get_path(CFG, "tables") / "stage_02_ingestion_summary.csv"
FILES = CFG["raw_data"]["expected_files"]
PARQUETS = [INTERIM / f.replace(".csv", ".parquet") for f in FILES]

pytestmark = pytest.mark.skipif(not all(p.exists() for p in PARQUETS),
                                reason="Stage 02 output not found - run the ingestion first")


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def test_row_counts_match_summary_table(con):
    with open(SUMMARY, encoding="utf-8") as f:
        expected = {row["output_file"]: int(row["csv_rows"]) for row in csv.DictReader(f)}
    for p in PARQUETS:
        rows = con.execute(f"SELECT COUNT(*) FROM read_parquet('{p.as_posix()}')").fetchone()[0]
        assert rows == expected[p.name], p.name


def test_all_files_have_identical_schema(con):
    schemas = {tuple(con.execute(f"DESCRIBE SELECT * FROM read_parquet('{p.as_posix()}')").fetchall())
               for p in PARQUETS}
    assert len(schemas) == 1


def test_standard_column_names_only(con):
    p = PARQUETS[0]                         # the 2015 file had RateCodeID
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{p.as_posix()}')").fetchall()]
    assert "RatecodeID" in cols and "RateCodeID" not in cols


@pytest.mark.parametrize("csv_name", FILES)
def test_source_file_column_matches_file(con, csv_name):
    p = INTERIM / csv_name.replace(".csv", ".parquet")
    values = con.execute(f"SELECT DISTINCT source_file FROM read_parquet('{p.as_posix()}')").fetchall()
    assert values == [(csv_name,)]
