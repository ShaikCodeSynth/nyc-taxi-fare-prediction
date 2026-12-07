"""Integration: the real raw CSV files match the agreed column list."""
import pytest

from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.validation.schema import (
    classified_columns, compare_columns, read_csv_header, standardise_columns,
)

CFG = load_config()
RAW_DIR = get_path(CFG, "raw_data")
FILES = CFG["raw_data"]["expected_files"]


@pytest.mark.parametrize("name", FILES)
def test_raw_file_matches_classified_columns(name):
    path = RAW_DIR / name
    if not path.exists():
        pytest.skip(f"raw file not available: {name}")
    business = CFG["business"]
    columns = standardise_columns(read_csv_header(path), business["column_renames"])
    missing, unexpected = compare_columns(columns, classified_columns(business["columns"]))
    assert missing == [] and unexpected == []


def test_all_files_have_identical_columns_after_renaming():
    available = [RAW_DIR / n for n in FILES if (RAW_DIR / n).exists()]
    if len(available) < 2:
        pytest.skip("need at least two raw files")
    renames = CFG["business"]["column_renames"]
    headers = {tuple(standardise_columns(read_csv_header(p), renames)) for p in available}
    assert len(headers) == 1   # same names, same order in every file
