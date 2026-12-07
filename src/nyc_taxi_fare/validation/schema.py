"""Column/schema checks shared by several stages.

Used by:
    Stage 01 - confirm the raw files match data_requirements.md
    Stage 02 - standardise column names during ingestion
    Stage 06 - block forbidden (after-ride) columns from the model
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

USAGE_CLASSES = ("feature", "target", "cleaning", "forbidden")


def read_csv_header(path: Path | str) -> list[str]:
    """Return the column names of a CSV file by reading only its first line.

    Reading one line is instant, even for a 2 GB file.
    "utf-8-sig" also removes an invisible byte-order mark (BOM) if the file has one.
    """
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = next(csv.reader(f), None)
    if not header:
        raise ValueError(f"File has no header row: {path}")
    return [name.strip() for name in header]


def standardise_columns(columns: list[str], renames: dict[str, str]) -> list[str]:
    """Apply known renames, e.g. {'RateCodeID': 'RatecodeID'}."""
    return [renames.get(name, name) for name in columns]


def classified_columns(columns_cfg: dict[str, list[str]]) -> list[str]:
    """All column names from the usage classes, in class order."""
    return [col for cls in USAGE_CLASSES for col in columns_cfg.get(cls, [])]


def find_duplicate_classifications(columns_cfg: dict[str, list[str]]) -> list[str]:
    """Columns listed more than once across the usage classes (should be none)."""
    counts = Counter(classified_columns(columns_cfg))
    return sorted(col for col, n in counts.items() if n > 1)


def compare_columns(actual: list[str], expected: list[str]) -> tuple[list[str], list[str]]:
    """Return (missing, unexpected): expected-but-absent and present-but-unknown columns."""
    actual_set, expected_set = set(actual), set(expected)
    missing = sorted(expected_set - actual_set)
    unexpected = sorted(actual_set - expected_set)
    return missing, unexpected


def find_leakage(feature_columns: list[str], blocked_columns: list[str]) -> list[str]:
    """Feature columns that are forbidden or are the target (data leakage)."""
    return sorted(set(feature_columns) & set(blocked_columns))
