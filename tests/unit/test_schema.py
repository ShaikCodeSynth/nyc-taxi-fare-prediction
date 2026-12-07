"""Unit tests for nyc_taxi_fare.validation.schema."""
from pathlib import Path

import pytest

from nyc_taxi_fare.validation.schema import (
    classified_columns, compare_columns, find_duplicate_classifications,
    find_leakage, read_csv_header, standardise_columns,
)


def _write(tmp_path: Path, text: str, encoding: str = "utf-8") -> Path:
    path = tmp_path / "sample.csv"
    path.write_text(text, encoding=encoding)
    return path


def test_read_csv_header_reads_first_line_and_strips_spaces(tmp_path):
    path = _write(tmp_path, " a , b ,c\n1,2,3\n")
    assert read_csv_header(path) == ["a", "b", "c"]


def test_read_csv_header_removes_bom(tmp_path):
    path = _write(tmp_path, "VendorID,fare_amount\n1,5\n", encoding="utf-8-sig")
    assert read_csv_header(path)[0] == "VendorID"


def test_read_csv_header_empty_file_raises(tmp_path):
    path = _write(tmp_path, "")
    with pytest.raises(ValueError, match="no header"):
        read_csv_header(path)


def test_standardise_columns_renames_only_known_names():
    result = standardise_columns(["VendorID", "RateCodeID"], {"RateCodeID": "RatecodeID"})
    assert result == ["VendorID", "RatecodeID"]


def test_classified_columns_keeps_class_order():
    cfg = {"forbidden": ["z"], "feature": ["a"], "target": ["t"]}
    assert classified_columns(cfg) == ["a", "t", "z"]


def test_find_duplicate_classifications_detects_column_in_two_classes():
    cfg = {"feature": ["a", "b"], "cleaning": ["b"]}
    assert find_duplicate_classifications(cfg) == ["b"]


def test_find_duplicate_classifications_none():
    cfg = {"feature": ["a"], "target": ["t"]}
    assert find_duplicate_classifications(cfg) == []


def test_compare_columns_reports_missing_and_unexpected():
    missing, unexpected = compare_columns(["a", "b", "x"], ["a", "b", "c"])
    assert missing == ["c"]
    assert unexpected == ["x"]


def test_find_leakage_detects_forbidden_feature():
    assert find_leakage(["passenger_count", "total_amount"],
                        ["total_amount", "fare_amount"]) == ["total_amount"]


def test_find_leakage_clean_features():
    assert find_leakage(["passenger_count"], ["total_amount", "fare_amount"]) == []
