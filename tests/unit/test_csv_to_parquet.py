"""Unit tests for nyc_taxi_fare.ingestion.csv_to_parquet (tiny CSVs only)."""
from pathlib import Path

import duckdb
import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.ingestion.csv_to_parquet import (
    ConversionResult, build_select_sql, connect, convert_csv_to_parquet,
    count_csv_rows, parquet_schema,
)
from nyc_taxi_fare.validation.schema import read_csv_header

CFG = load_config()
TYPES = CFG["ingestion"]["column_types"]
RENAMES = CFG["business"]["column_renames"]

HEADER_2015 = ("VendorID,tpep_pickup_datetime,tpep_dropoff_datetime,passenger_count,"
               "trip_distance,pickup_longitude,pickup_latitude,RateCodeID,store_and_fwd_flag,"
               "dropoff_longitude,dropoff_latitude,payment_type,fare_amount,extra,mta_tax,"
               "tip_amount,tolls_amount,improvement_surcharge,total_amount")
ROW = ("2,2015-01-15 19:05:39,2015-01-15 19:23:42,1,1.59,-73.9938,40.7501,1,N,"
       "-73.9747,40.7506,1,12,1,0.5,3.25,0,0.3,17.05")


def _csv(tmp_path: Path, rows: list[str], final_newline: bool = True) -> Path:
    path = tmp_path / "tiny.csv"
    text = "\n".join([HEADER_2015, *rows]) + ("\n" if final_newline else "")
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def con():
    connection = connect("1GB", 1)
    yield connection
    connection.close()


# ---- SQL building
def test_build_select_sql_renames_and_adds_source_file(tmp_path):
    path = _csv(tmp_path, [ROW])
    sql = build_select_sql(path, read_csv_header(path), RENAMES, TYPES, add_source_file=True)
    assert '"RateCodeID" AS "RatecodeID"' in sql
    assert "'tiny.csv' AS source_file" in sql


def test_build_select_sql_missing_type_raises(tmp_path):
    with pytest.raises(KeyError, match="No data type"):
        build_select_sql(tmp_path / "x.csv", ["unknown_column"], {}, TYPES, True)


# ---- independent row counter
def test_count_csv_rows_with_final_newline(tmp_path):
    assert count_csv_rows(_csv(tmp_path, [ROW, ROW, ROW])) == 3


def test_count_csv_rows_without_final_newline(tmp_path):
    assert count_csv_rows(_csv(tmp_path, [ROW, ROW], final_newline=False)) == 2


def test_count_csv_rows_header_only(tmp_path):
    assert count_csv_rows(_csv(tmp_path, [])) == 0


# ---- conversion
def test_convert_creates_typed_parquet_with_matching_rows(tmp_path, con):
    path = _csv(tmp_path, [ROW, ROW, ROW])
    out = tmp_path / "out" / "tiny.parquet"
    result = convert_csv_to_parquet(con, path, out, read_csv_header(path), RENAMES, TYPES)
    assert out.is_file()
    assert result.csv_rows == result.parquet_rows == 3
    schema = dict(parquet_schema(con, out))
    assert schema["RatecodeID"] == "SMALLINT"
    assert schema["tpep_pickup_datetime"] == "TIMESTAMP"
    assert schema["fare_amount"] == "DOUBLE"
    assert "RateCodeID" not in schema


def test_convert_adds_source_file_values(tmp_path, con):
    path = _csv(tmp_path, [ROW, ROW])
    out = tmp_path / "tiny.parquet"
    convert_csv_to_parquet(con, path, out, read_csv_header(path), RENAMES, TYPES)
    values = con.execute(f"SELECT DISTINCT source_file FROM read_parquet('{out.as_posix()}')").fetchall()
    assert values == [("tiny.csv",)]


def test_convert_leaves_no_tmp_file(tmp_path, con):
    path = _csv(tmp_path, [ROW])
    out = tmp_path / "tiny.parquet"
    convert_csv_to_parquet(con, path, out, read_csv_header(path), RENAMES, TYPES)
    assert not (tmp_path / "tiny.parquet.tmp").exists()


def test_convert_bad_value_raises_and_writes_no_parquet(tmp_path, con):
    bad_row = ROW.replace(",12,1,0.5,", ",twelve,1,0.5,")    # text in fare_amount
    path = _csv(tmp_path, [ROW, bad_row])
    out = tmp_path / "tiny.parquet"
    with pytest.raises(duckdb.Error):
        convert_csv_to_parquet(con, path, out, read_csv_header(path), RENAMES, TYPES)
    assert not out.exists()          # never a half-written "finished" file


# ---- result object
def test_conversion_result_properties():
    r = ConversionResult("a.csv", Path("a.parquet"), csv_rows=10, parquet_rows=9,
                         csv_bytes=1000, parquet_bytes=250, seconds=1.0)
    assert r.rows_match is False
    assert r.compression_ratio == 0.25
