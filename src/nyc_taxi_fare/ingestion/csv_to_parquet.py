"""Convert raw CSV files to typed, compressed Parquet with DuckDB.

DuckDB streams the CSV in chunks, so a 2 GB file never has to fit in memory.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import duckdb


@dataclass
class ConversionResult:
    """What happened to one file (used for the log and the checks)."""
    source_file: str
    output_file: Path
    csv_rows: int          # data rows counted directly in the CSV text
    parquet_rows: int      # rows counted in the written Parquet file
    csv_bytes: int
    parquet_bytes: int
    seconds: float

    @property
    def rows_match(self) -> bool:
        return self.csv_rows == self.parquet_rows

    @property
    def compression_ratio(self) -> float:
        return self.parquet_bytes / self.csv_bytes if self.csv_bytes else 0.0


def connect(memory_limit: str, threads: int) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB connection with explicit resource limits."""
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory_limit}'")
    con.execute(f"SET threads = {int(threads)}")
    con.execute("SET preserve_insertion_order = false")  # less memory when writing
    con.execute("SET enable_progress_bar = false")       # clean console; the log records progress
    return con


def _quote(name: str) -> str:
    """Quote an SQL identifier: VendorID -> "VendorID"."""
    return '"' + name.replace('"', '""') + '"'


def _sql_string(text: str) -> str:
    """SQL string literal: C:\\a'b -> 'C:\\a''b'."""
    return "'" + text.replace("'", "''") + "'"


def build_select_sql(csv_path: Path, raw_columns: list[str], renames: dict[str, str],
                     column_types: dict[str, str], add_source_file: bool) -> str:
    """SQL that reads the CSV with fixed types and returns standard column names.

    raw_columns are the names in the file's header (e.g. 'RateCodeID');
    column_types are keyed by the standard names (e.g. 'RatecodeID').
    """
    standard = [renames.get(c, c) for c in raw_columns]
    missing = [c for c in standard if c not in column_types]
    if missing:
        raise KeyError(f"No data type configured for columns: {missing}")

    # read_csv 'columns' = every column in file order, with its type -> no guessing
    columns_spec = ", ".join(f"{_sql_string(raw)}: {_sql_string(column_types[std])}"
                             for raw, std in zip(raw_columns, standard))
    select_list = [f"{_quote(raw)} AS {_quote(std)}" for raw, std in zip(raw_columns, standard)]
    if add_source_file:
        select_list.append(f"{_sql_string(Path(csv_path).name)} AS source_file")

    return (f"SELECT {', '.join(select_list)} "
            f"FROM read_csv({_sql_string(Path(csv_path).as_posix())}, "
            f"header = true, columns = {{{columns_spec}}})")


def count_csv_rows(csv_path: Path, chunk_size: int = 64 * 1024 * 1024) -> int:
    """Count data rows (lines minus header) by scanning the raw bytes.

    Independent of DuckDB, so it can be used to check that no rows were lost.
    """
    lines, last_byte = 0, b""
    with open(csv_path, "rb") as f:
        while chunk := f.read(chunk_size):
            lines += chunk.count(b"\n")
            last_byte = chunk[-1:]
    if last_byte and last_byte != b"\n":
        lines += 1                      # last line without a final newline
    return max(lines - 1, 0)            # minus the header line


def parquet_row_count(con: duckdb.DuckDBPyConnection, parquet_path: Path) -> int:
    """Row count from the Parquet file itself."""
    sql = f"SELECT COUNT(*) FROM read_parquet({_sql_string(Path(parquet_path).as_posix())})"
    return con.execute(sql).fetchone()[0]


def parquet_schema(con: duckdb.DuckDBPyConnection, parquet_path: Path) -> list[tuple[str, str]]:
    """[(column name, DuckDB type)] of a Parquet file."""
    sql = f"DESCRIBE SELECT * FROM read_parquet({_sql_string(Path(parquet_path).as_posix())})"
    return [(row[0], row[1]) for row in con.execute(sql).fetchall()]


def convert_csv_to_parquet(con: duckdb.DuckDBPyConnection, csv_path: Path, out_path: Path,
                           raw_columns: list[str], renames: dict[str, str],
                           column_types: dict[str, str], compression: str = "zstd",
                           add_source_file: bool = True) -> ConversionResult:
    """Convert one CSV to Parquet safely and return counts for verification.

    Writes to '<out>.tmp' first and renames it only after success, so a
    crash never leaves a half-written file that looks complete.
    """
    csv_path, out_path = Path(csv_path), Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    tmp_path.unlink(missing_ok=True)

    start = time.perf_counter()
    select_sql = build_select_sql(csv_path, raw_columns, renames, column_types, add_source_file)
    con.execute(f"COPY ({select_sql}) TO {_sql_string(tmp_path.as_posix())} "
                f"(FORMAT parquet, COMPRESSION {compression})")
    parquet_rows = parquet_row_count(con, tmp_path)
    tmp_path.replace(out_path)                     # atomic rename on the same drive
    seconds = time.perf_counter() - start

    return ConversionResult(
        source_file=csv_path.name,
        output_file=out_path,
        csv_rows=count_csv_rows(csv_path),
        parquet_rows=parquet_rows,
        csv_bytes=csv_path.stat().st_size,
        parquet_bytes=out_path.stat().st_size,
        seconds=seconds,
    )
