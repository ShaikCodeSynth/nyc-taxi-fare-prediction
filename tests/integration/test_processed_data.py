"""Integration: the Stage 04 clean and quarantine files agree with each other and with Stage 02."""
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config

CFG = load_config()
STEMS = [Path(f).stem for f in CFG["raw_data"]["expected_files"]]
INTERIM = {s: get_path(CFG, "interim_data") / f"{s}.parquet" for s in STEMS}
CLEAN = {s: get_path(CFG, "processed_data") / f"{s}.parquet" for s in STEMS}
QUAR = {s: get_path(CFG, "quarantine_data") / f"{s}{CFG['cleaning']['quarantine_suffix']}.parquet"
        for s in STEMS}
SUMMARY = get_path(CFG, "tables") / CFG["cleaning"]["output_table"]
STAGE_02 = get_path(CFG, "tables") / "stage_02_ingestion_summary.csv"

pytestmark = pytest.mark.skipif(
    not (SUMMARY.exists() and all(p.exists() for p in [*CLEAN.values(), *QUAR.values()])),
    reason="Stage 04 output not found - run the data cleaning first")


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def summary():
    return pd.read_csv(SUMMARY).set_index("source_file")


def _rows(con, path: Path) -> int:
    return con.execute(f"SELECT COUNT(*) FROM read_parquet('{path.as_posix()}')").fetchone()[0]


def _schema(con, path: Path) -> list[tuple]:
    return [(c[0], c[1]) for c in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{path.as_posix()}')").fetchall()]


@pytest.mark.parametrize("stem", STEMS)
def test_file_row_counts_match_summary_and_reconcile(con, summary, stem):
    row = summary.loc[f"{stem}.parquet"]
    clean, quar = _rows(con, CLEAN[stem]), _rows(con, QUAR[stem])
    assert (clean, quar) == (row["clean_rows"], row["quarantine_rows"])
    assert clean + quar == _rows(con, INTERIM[stem]) == row["input_rows"]


def test_total_matches_stage_02(summary):
    expected = int(pd.read_csv(STAGE_02)["parquet_rows"].sum())
    assert int((summary["clean_rows"] + summary["quarantine_rows"]).sum()) == expected


def test_quarantine_rule_counts_match_summary(con, summary):
    files = ", ".join(f"'{p.as_posix()}'" for p in QUAR.values())
    counts = dict(con.execute(f"""
        SELECT rule, COUNT(*) FROM (SELECT unnest(failed_rules) AS rule FROM read_parquet([{files}]))
        GROUP BY rule""").fetchall())
    rule_cols = [c for c in summary.columns if c.startswith("DQ-")]
    assert counts == {c: int(summary[c].sum()) for c in rule_cols if summary[c].sum() > 0}


def test_every_quarantined_row_has_a_reason(con):
    files = ", ".join(f"'{p.as_posix()}'" for p in QUAR.values())
    assert con.execute(f"SELECT COUNT(*) FROM read_parquet([{files}]) "
                       "WHERE len(failed_rules) = 0").fetchone()[0] == 0


@pytest.mark.parametrize("stem", STEMS)
def test_clean_schema_equals_interim_schema(con, stem):
    assert _schema(con, CLEAN[stem]) == _schema(con, INTERIM[stem])
