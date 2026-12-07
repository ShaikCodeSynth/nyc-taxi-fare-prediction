"""Split one interim Parquet file into clean rows and quarantined rows.

Every row ends up in exactly one place:
  clean       -> breaks no rule and is not an extra duplicate copy (sorted by pickup time)
  quarantine  -> breaks at least one rule; column 'failed_rules' says which

The rules are the same Rule objects Stage 03 measured (quality_rules.build_rules),
so measuring and cleaning can never disagree.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from nyc_taxi_fare.validation.quality_rules import Rule

DUPLICATE_RULE = "DQ-08"
FLAGGED = "flagged"          # temporary table: input rows + failed_rules
SORT_COLUMN = "tpep_pickup_datetime"


@dataclass
class CleaningResult:
    """What happened to one file (used for the log, the summary table and the checks)."""
    source_file: str
    clean_file: Path
    quarantine_file: Path
    input_rows: int
    clean_rows: int
    quarantine_rows: int
    seconds: float
    rule_counts: dict[str, int] = field(default_factory=dict)   # rows breaking each rule

    @property
    def reconciled(self) -> bool:
        """No row lost and none counted twice."""
        return self.clean_rows + self.quarantine_rows == self.input_rows

    @property
    def quarantine_pct(self) -> float:
        return self.quarantine_rows / self.input_rows * 100 if self.input_rows else 0.0


def _path(p: Path) -> str:
    """Path as an SQL string literal."""
    return "'" + Path(p).as_posix().replace("'", "''") + "'"


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def failed_rules_sql(rules: list[Rule]) -> str:
    """SQL list of the rule ids a row breaks, e.g. ['DQ-01', 'DQ-05'] or [].

    One CASE per rule gives the id or NULL; list_distinct drops the NULLs and
    list_sort puts the ids in a fixed order.
    """
    cases = ", ".join(f"CASE WHEN {r.violation_sql} THEN '{r.rule_id}' END" for r in rules)
    return f"list_sort(list_distinct([{cases}]))"


def _parquet_rows(con: duckdb.DuckDBPyConnection, path: Path) -> int:
    return con.execute(f"SELECT COUNT(*) FROM read_parquet({_path(path)})").fetchone()[0]


def clean_file(con: duckdb.DuckDBPyConnection, interim_file: Path, clean_out: Path,
               quarantine_out: Path, rules: list[Rule], compression: str = "zstd") -> CleaningResult:
    """Apply the rules to one interim Parquet file and write clean + quarantine files.

    DQ-08: among identical rows the first copy is judged by the other rules like any
    row; every extra copy is quarantined with 'DQ-08' added to its failed_rules.
    Files are written as .tmp and renamed only after the row counts reconcile.
    """
    start = time.perf_counter()
    columns = [c[0] for c in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet({_path(interim_file)})").fetchall()]
    col_list = ", ".join(_quote(c) for c in columns)

    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE {FLAGGED} AS
        WITH numbered AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY {col_list}) AS _copy
            FROM read_parquet({_path(interim_file)})
        )
        SELECT {col_list},
               list_sort(list_distinct(list_concat(
                   {failed_rules_sql(rules)},
                   CASE WHEN _copy > 1 THEN ['{DUPLICATE_RULE}'] ELSE [] END
               ))) AS failed_rules
        FROM numbered
    """)
    try:
        input_rows = con.execute(f"SELECT COUNT(*) FROM {FLAGGED}").fetchone()[0]
        rule_ids = [r.rule_id for r in rules] + [DUPLICATE_RULE]
        counts = con.execute("SELECT " + ", ".join(
            f"COUNT(*) FILTER (WHERE list_contains(failed_rules, '{rid}'))" for rid in rule_ids)
            + f" FROM {FLAGGED}").fetchone()

        tmp_clean = clean_out.with_name(clean_out.name + ".tmp")
        tmp_quar = quarantine_out.with_name(quarantine_out.name + ".tmp")
        for out in (clean_out, quarantine_out):
            out.parent.mkdir(parents=True, exist_ok=True)
        # sorted by pickup time: smaller files and faster time-range queries later
        con.execute(f"""COPY (SELECT {col_list} FROM {FLAGGED} WHERE len(failed_rules) = 0
                              ORDER BY {_quote(SORT_COLUMN)})
                        TO {_path(tmp_clean)} (FORMAT parquet, COMPRESSION {compression})""")
        con.execute(f"""COPY (SELECT * FROM {FLAGGED} WHERE len(failed_rules) > 0)
                        TO {_path(tmp_quar)} (FORMAT parquet, COMPRESSION {compression})""")
    finally:
        con.execute(f"DROP TABLE IF EXISTS {FLAGGED}")

    result = CleaningResult(
        source_file=interim_file.name, clean_file=clean_out, quarantine_file=quarantine_out,
        input_rows=input_rows, clean_rows=_parquet_rows(con, tmp_clean),
        quarantine_rows=_parquet_rows(con, tmp_quar), seconds=0.0,
        rule_counts=dict(zip(rule_ids, counts)))

    if not result.reconciled:                     # never leave unverified output behind
        tmp_clean.unlink(missing_ok=True)
        tmp_quar.unlink(missing_ok=True)
        raise RuntimeError(f"{interim_file.name}: clean {result.clean_rows:,} + quarantine "
                           f"{result.quarantine_rows:,} != input {input_rows:,}")
    tmp_clean.replace(clean_out)
    tmp_quar.replace(quarantine_out)
    result.seconds = time.perf_counter() - start
    return result
