"""Build docs/guides/02_NYC_Taxi_Data_Ingestion_Guide.pdf (Stage 02, Steps 1-7).

All code, logs and result tables are read from the project files, and the
tests are run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_02_guide.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "02_NYC_Taxi_Data_Ingestion_Guide.pdf"
LOG_02 = ROOT / "logs" / "stage_02_data_ingestion.log"
LOGS_REGRESSION = {"Stage 00": ROOT / "logs" / "stage_00_environment_check.log",
                   "Stage 01": ROOT / "logs" / "stage_01_business_check.log"}
SUMMARY = ROOT / "reports" / "tables" / "stage_02_ingestion_summary.csv"
GUIDE_DATE = "2026-12-07"
MB = 1024 ** 2

STEPS = [
    r"Add the ingestion section to configs\config.yaml",
    r"Create src\nyc_taxi_fare\ingestion\csv_to_parquet.py",
    r"Create scripts\run_stage_02_data_ingestion.py",
    "Create tests (10 unit + 7 integration runs)",
    "Run the ingestion, all tests and regression checks",
    "Correct documents with measured numbers, update README",
    "Build this PDF guide",
]

TRY_OUT = """csv_rows=3, parquet_rows=3   -> rows_match: True
  VendorID                SMALLINT
  tpep_pickup_datetime    TIMESTAMP
  tpep_dropoff_datetime   TIMESTAMP
  passenger_count         SMALLINT
  trip_distance           DOUBLE
  pickup_longitude        DOUBLE
  pickup_latitude         DOUBLE
  RatecodeID              SMALLINT      <- renamed from RateCodeID
  store_and_fwd_flag      VARCHAR
  dropoff_longitude       DOUBLE
  dropoff_latitude        DOUBLE
  payment_type            SMALLINT
  fare_amount             DOUBLE
  extra                   DOUBLE
  mta_tax                 DOUBLE
  tip_amount              DOUBLE
  tolls_amount            DOUBLE
  improvement_surcharge   DOUBLE
  total_amount            DOUBLE
  source_file             VARCHAR       <- lineage column
Sample rows: (1, 12.0, 2015-01-15 19:05:39, 'tiny_2015.csv') ...
Note: the tiny Parquet (3 KB) is bigger than its CSV (752 bytes): Parquet stores a
schema and statistics in every file; the saving only shows on large files."""


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def summary_rows() -> list[dict]:
    with open(SUMMARY, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def status_line(log_path: Path) -> str:
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("EXECUTION STATUS"):
            return line.split(":", 1)[1].strip()
    return "not found"


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    log_02 = LOG_02.read_text(encoding="utf-8")
    rows = summary_rows()
    total_rows = sum(int(r["csv_rows"]) for r in rows)
    total_csv = sum(float(r["csv_gb"]) for r in rows)
    total_pq = sum(float(r["parquet_gb"]) for r in rows)
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"

    story = cover_page("Stage 02 - Data Ingestion Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 02, Steps 1 - 7 (all completed)"),
        ("Result", f"{total_rows:,} rows ingested, 0 lost; {total_csv:.2f} GB CSV -> "
                   f"{total_pq:.2f} GB Parquet; tests: {passed_line}"),
        ("Next", "Stage 03 - Data Understanding"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Data ingestion</b> moves raw data into a form the project can use fast and "
        "reliably. It does <b>not</b> clean anything: it only changes the <b>format</b> "
        "(CSV to Parquet) and fixes <b>structure</b> (column names, data types). Cleaning "
        "is Stage 04."))
    story.append(P("Why Parquet instead of CSV", "h2"))
    story += table(["", "CSV", "Parquet"], [
        ["Size", "6.89 GB", "0.88 GB here (12-14% of the CSV, zstd compressed)"],
        ["Read speed", "Slow: every value is text that must be parsed",
         "Much faster: stored in binary form"],
        ["Data types", "None, everything is text", "Saved inside the file (dates stay dates)"],
        ["Read one column", "Must read the whole file", "Reads only that column (columnar)"],
    ], [30, 60, 75])
    story.append(P("Parquet is the industry standard for analytics data (Spark, Snowflake, "
                   "BigQuery, pandas, DuckDB)."))
    story.append(P("Resources on this PC (they set the DuckDB limits)", "h2"))
    story += table(["Resource", "This PC", "Decision"], [
        ["RAM", "23.7 GB total, 12.2 GB free", "DuckDB memory limit 8 GB"],
        ["CPU", "8 logical cores", "DuckDB uses 6, leaving 2 for Windows"],
        ["Disk", "358 GB free", "Plenty for the ~1 GB output"],
    ], [30, 60, 75])
    story += code('$cs = Get-CimInstance Win32_ComputerSystem\n'
                  '"RAM total : {0:N1} GB" -f ($cs.TotalPhysicalMemory/1GB)\n'
                  '"CPU cores : {0}" -f $cs.NumberOfLogicalProcessors\n'
                  '"Disk free : {0:N1} GB" -f ((Get-PSDrive C).Free/1GB)',
                  "PowerShell used to check")
    story.append(P("Stage 02 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Add the ingestion section to configs\\config.yaml",
        "Settings for the conversion: output format, compression, DuckDB limits and the "
        "data type of every column (names after the Stage 01 renames).",
        ["<b>Explicit types instead of auto-detection:</b> auto-detection guesses from a "
         "sample, so one odd value can make a column text in one month and a number in "
         "another. Explicit types give every file the <b>same schema</b>.",
         "<b>TIMESTAMP</b> for dates (sort, filter by month, extract the hour later); "
         "<b>SMALLINT</b> for small codes (2 bytes instead of 8).",
         "<b>DOUBLE</b> for coordinates: a 4-byte float keeps only ~7 digits, about 1 metre "
         "lost on -73.98123. <b>DOUBLE</b> for money is fine for modelling; DECIMAL would be "
         "the choice for accounting.",
         "<b>zstd</b>: smaller files than the default 'snappy', still fast to read.",
         "<b>source_file</b> column: data lineage (each row traceable to its CSV) and an easy "
         "train/test split by month in Stage 06.",
         "<b>8 GB / 6 threads</b> match this PC; on another machine only these lines change.",
         "If a value does not fit its type, the run <b>stops with a clear error</b> instead "
         "of silently turning the value into an empty cell."],
        files=[("configs\\config.yaml (ingestion section; full file in the Stage 01 guide)",
                read("configs/config.yaml").split("# Stage 02 - Data Ingestion", 1)[-1]
                .split("\n", 2)[-1])],
        result=code("Sections: ['project', 'paths', 'raw_data', 'logging', 'business', 'ingestion']\n"
                    "Typed columns: 19\n"
                    "Same as classified columns: True\n"
                    "33 passed (existing tests unaffected)"),
    )

    # ---- step 2
    story += step(
        2, "Create src\\nyc_taxi_fare\\ingestion\\csv_to_parquet.py",
        "A new subpackage " + mono("ingestion\\") + " with the reusable conversion functions. "
        "The runner (Step 3) only calls them.",
        ["<b>read_csv with columns={...}</b>: every column gets its configured type; DuckDB "
         "guesses nothing.",
         "<b>Independent row count</b> (" + mono("count_csv_rows") + "): CSV lines are counted "
         "from the raw bytes <b>without DuckDB</b> and compared with the Parquet count. You "
         "never verify a tool with the same tool.",
         "<b>.tmp then rename:</b> a crash leaves only a .tmp file, never a broken .parquet "
         "that looks finished.",
         "<b>ConversionResult</b> dataclass: one tidy object per file with every number the "
         "log and checks need.",
         mono("_quote") + " / " + mono("_sql_string") + ": names and paths with quotes or "
         "spaces cannot break the SQL.",
         mono("preserve_insertion_order = false") + ": DuckDB need not keep row order when "
         "writing, which saves memory on big files."],
        files=[("src\\nyc_taxi_fare\\ingestion\\__init__.py",
                read("src/nyc_taxi_fare/ingestion/__init__.py")),
               ("src\\nyc_taxi_fare\\ingestion\\csv_to_parquet.py",
                read("src/nyc_taxi_fare/ingestion/csv_to_parquet.py"))],
        extra=[P("Conversion flow", "h2"),
               code("CSV file --> DuckDB reads it in streaming chunks (never all in RAM)\n"
                    "         --> rename columns (RateCodeID -> RatecodeID)\n"
                    "         --> apply the 19 data types from config\n"
                    "         --> add source_file column\n"
                    "         --> write  <name>.parquet.tmp  (zstd compressed)\n"
                    "         --> count rows in the Parquet file\n"
                    "         --> rename .tmp -> .parquet   (only when complete)")],
        result=code(TRY_OUT, "Try-out on a tiny 2015-style CSV (temporary folder, not the real data)"),
    )

    # ---- step 3
    story += step(
        3, "Create scripts\\run_stage_02_data_ingestion.py",
        "The Stage 02 runner: converts all 4 files, verifies them, and writes "
        + mono("logs\\stage_02_data_ingestion.log") + " and "
        + mono("reports\\tables\\stage_02_ingestion_summary.csv") + ".",
        ["<b>Check inputs before heavy work</b>: fail in 1 second instead of after minutes.",
         mono("try / finally: con.close()") + ": the DuckDB connection is always closed.",
         mono("except duckdb.Error") + ": a type error becomes a clear ING-900 log line "
         "instead of a crash without a log.",
         "<b>Separate verification stage</b>: converting and proving the conversion are "
         "different jobs.",
         "<b>Summary table</b>: the log is for reading; the CSV table is for machines and "
         "later stages.",
         "<b>Always rebuilds</b> from raw: slower, but output always matches the current code "
         "and config (reproducibility).",
         "<b>Fix made in Step 6:</b> the per-file label 'Duration' became 'Conversion Time', "
         "because the independent CSV line count runs after it."],
        files=[("scripts\\run_stage_02_data_ingestion.py",
                read("scripts/run_stage_02_data_ingestion.py"))],
        extra=[P("What it does", "h2"),
               table(["Log stage", "Does", "Fails if"], [
                   ["1. Setup", "DuckDB version and settings; inputs exist; every column has a type",
                    "File missing or untyped column"],
                   ["2. Conversion", "Converts each file; rows, sizes, time", "DuckDB error"],
                   ["3. Verification", "CSV rows = Parquet rows; 20 expected columns and types; "
                    "one shared schema", "Any lost row or schema difference"],
                   ["4. Summary", "Totals and the summary table", "-"],
               ], [30, 90, 45])],
        result=[P("Script created and syntax-checked; run in Step 5.")],
    )

    # ---- step 4
    story += step(
        4, "Create the tests",
        "Unit tests with tiny 3-row CSVs, and integration tests on the real Parquet output.",
        [mono("test_convert_bad_value_raises_and_writes_no_parquet") + " is the key test: "
         "bad data <b>stops</b> the run and leaves no broken file.",
         mono("pytestmark = skipif(...)") + " skips the integration file until the Parquet "
         "files exist, then it runs automatically.",
         "The summary-table test cross-checks three independent sources: CSV line count, "
         "Parquet count and the saved table."],
        files=[("tests\\unit\\test_csv_to_parquet.py", read("tests/unit/test_csv_to_parquet.py")),
               ("tests\\integration\\test_interim_parquet.py",
                read("tests/integration/test_interim_parquet.py"))],
        result=code("43 passed, 7 skipped\n"
                    "SKIPPED [7] tests\\integration\\test_interim_parquet.py: "
                    "Stage 02 output not found - run the ingestion first",
                    "Before the ingestion ran"),
    )

    # ---- step 5
    results_table = table(
        ["File", "Rows", "CSV", "Parquet", "Of CSV", "Rows match"],
        [[r["source_file"].replace(".csv", ""), f"{int(r['csv_rows']):,}",
          f"{float(r['csv_gb']):.2f} GB", f"{float(r['parquet_gb']) * 1024:.0f} MB",
          f"{float(r['compression_ratio']):.0%}",
          "<font color='#1E7B34'><b>YES</b></font>" if r["rows_match"] == "True" else "NO"]
         for r in rows]
        + [["<b>Total</b>", f"<b>{total_rows:,}</b>", f"<b>{total_csv:.2f} GB</b>",
            f"<b>{total_pq:.2f} GB</b>", f"<b>{total_pq / total_csv:.0%}</b>", ""]],
        [42, 28, 22, 24, 18, 22])
    story += step(
        5, "Run the ingestion, all tests and the regression checks",
        "Convert the 4 real files, run every test (the 7 skipped integration tests now run), "
        "and rerun Stage 00 and Stage 01.",
        ["The real run proves the code works on 47 million rows, not only on 3-row samples.",
         "Regression checks prove the earlier stages still pass after this stage's changes."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_02_data_ingestion.py\n"
                   "python -m pytest tests -v\n"
                   "python scripts\\run_stage_00_environment_check.py\n"
                   "python scripts\\run_stage_01_business_check.py")],
        extra=[P("Results", "h2"), results_table,
               note("<b>Findings:</b> (1) 47,248,845 rows, more than the ~45 million estimated "
                    "in Stage 01, so the documents were corrected in Step 6. (2) Parquet is "
                    "12-14% of the CSV size, far better than the 25-35% estimated. (3) The whole "
                    "run takes about 35 seconds, not the 3-10 minutes estimated."),
               table(["Regression check", "Result"],
                     [[k, status_line(v)] for k, v in LOGS_REGRESSION.items()], [60, 60])],
        result=code(log_02, "logs\\stage_02_data_ingestion.log (complete, latest run)")
        + code(SUMMARY.read_text(encoding="utf-8"), "reports\\tables\\stage_02_ingestion_summary.csv")
        + code(pytest_output, "pytest output (all tests, run while building this guide)"),
    )

    # ---- step 6
    story += step(
        6, "Correct documents with measured numbers, update README",
        "Replace the row-count estimate with the measured count everywhere, rename one log "
        "label, and document Stage 02 in the README.",
        ["Business documents are the source of truth: an estimate is fine before the data is "
         "measured, but measured numbers must replace it.",
         "A search found the estimate in 4 places (one more than first listed).",
         "'7.4 GB' and '6.89 GB' are the same size (7.4 billion bytes = 6.89 GB with "
         "1 GB = 1024^3 bytes); 6.89 GB is used everywhere, matching the logs."],
        extra=[table(["File", "Change"], [
            ["problem_statement.md", "~45 million trips -> 47,248,845 trips (counted in Stage 02)"],
            ["data_requirements.md", "~45 million rows -> 47,248,845 rows (counted in Stage 02)"],
            ["assumptions_and_risks.md", "A-07: 45M rows -> 47.2M rows"],
            ["README.md", "47.2 million trips, 6.89 GB; Stage 02 Done; Data Ingestion section; "
                          "Setup step 8; Stage 02 guide listed"],
            ["run_stage_02_data_ingestion.py", "'Duration' -> 'Conversion Time'; ingestion rerun"],
        ], [55, 110])],
        files=[("README.md (complete, current)", read("README.md"))],
        result=[P("After the changes: ingestion rerun SUCCESS (33 s), 50/50 tests passed, "
                  "Stage 01 check SUCCESS.")],
    )

    # ---- step 7
    story += step(
        7, "Build this PDF guide",
        "Create " + mono("scripts\\build_stage_02_guide.py") + " using the shared "
        + mono("pdf_guide.py") + " module, and run it.",
        ["The builder only contains Stage 02 content; layout comes from the shared module.",
         "The result tables are read from the summary CSV, and the tests are run during the "
         "build, so the numbers in this guide are always current."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\build_stage_02_guide.py")],
        result=[P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- structure
    files_pq = sorted((ROOT / "data" / "interim").glob("*.parquet"))
    tree_lines = [
        "nyc-taxi-fare-prediction\\",
        T + "configs\\config.yaml                     + ingestion section",
        T + "data\\",
        V + T + "interim\\                           NEW output (Stage 02)",
    ]
    for i, p in enumerate(files_pq):
        branch = L if i == len(files_pq) - 1 else T
        tree_lines.append(V + V + branch + f"{p.name:<34}{p.stat().st_size / MB:>6.0f} MB")
    tree_lines += [
        V + L + "raw\\                               4 CSV files, 6.89 GB (unchanged)",
        T + "docs\\guides\\" + OUT.name,
        T + "logs\\stage_02_data_ingestion.log",
        T + "reports\\tables\\stage_02_ingestion_summary.csv",
        T + "scripts\\",
        V + T + "build_stage_02_guide.py",
        V + L + "run_stage_02_data_ingestion.py",
        T + "src\\nyc_taxi_fare\\ingestion\\",
        V + T + "__init__.py",
        V + L + "csv_to_parquet.py",
        L + "tests\\",
        "    " + T + "integration\\test_interim_parquet.py",
        "    " + L + "unit\\test_csv_to_parquet.py",
    ]
    story.append(P("New and changed files in Stage 02", "h1"))
    story += code("\n".join(tree_lines))
    story.append(PageBreak())

    story.append(P("Recreate Stage 02 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Step 1 - add the ingestion section to configs\\config.yaml (Step 1)\n"
        "# Steps 2-4 - create the ingestion package, runner and tests (Steps 2-4)\n\n"
        "# Step 5 - run\n"
        "python scripts\\run_stage_02_data_ingestion.py\n"
        "python -m pytest tests -v\n"
        "python scripts\\run_stage_00_environment_check.py\n"
        "python scripts\\run_stage_01_business_check.py\n\n"
        "# Step 6 - correct the documents, update README.md\n\n"
        "# Step 7 - build the guide\n"
        "python scripts\\build_stage_02_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Set data types explicitly", "Same schema for every file; bad values stop the run "
                                      "instead of disappearing"],
        ["Verify with an independent method", "Counting CSV lines without DuckDB proves DuckDB "
                                              "lost nothing"],
        ["Write to .tmp, then rename", "No half-written file ever looks complete"],
        ["Check inputs before heavy work", "Fail fast, with a clear message"],
        ["Replace estimates with measurements", "Documents stay the source of truth "
                                                "(47.2M rows, not ~45M)"],
        ["Fit resource limits to the machine", "8 GB / 6 threads: fast, and the PC stays usable"],
    ], [60, 105])

    story.append(P("Next: Stage 03 - Data Understanding", "h1"))
    story += bullets([
        "Profile every column of the 47.2 million rows with DuckDB: types, missing values, "
        "minimum, maximum, percentiles, distinct values.",
        "Check the data dictionary (Stage 01) against reality, e.g. payment_type and "
        "RatecodeID codes that are not in the documented list.",
        "Measure how many rows break each data quality rule DQ-01..DQ-08, and confirm or "
        "adjust the thresholds before Stage 04 applies them.",
        "Write the findings to reports\\tables\\ and a data understanding report.",
        "Guide: 03_NYC_Taxi_Data_Understanding_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 02 - Data Ingestion Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
