"""Build docs/guides/03_NYC_Taxi_Data_Understanding_Guide.pdf (Stage 03, Steps 1-9).

All code, logs and result tables are read from the project files, and the
tests are run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_03_guide.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "03_NYC_Taxi_Data_Understanding_Guide.pdf"
LOG_03 = ROOT / "logs" / "stage_03_data_understanding.log"
LOGS_REGRESSION = {"Stage 00": ROOT / "logs" / "stage_00_environment_check.log",
                   "Stage 01": ROOT / "logs" / "stage_01_business_check.log"}
GUIDE_DATE = "2026-12-07"

CFG = load_config()
TABLES = get_path(CFG, "tables")
TABLE_FILES = CFG["understanding"]["output_tables"]

STEPS = [
    r"Add the understanding and data_quality sections to configs\config.yaml",
    r"Create src\nyc_taxi_fare\analysis\profiling.py",
    r"Create src\nyc_taxi_fare\validation\quality_rules.py",
    r"Create scripts\run_stage_03_data_understanding.py",
    "Create tests (5 profiling + 14 quality-rule unit runs, 4 integration)",
    "Run the data understanding, all tests and regression checks",
    r"Write docs\data_understanding_report.md",
    "Update README.md (business documents checked, no fact was wrong)",
    "Build this PDF guide",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def config_part(start: str, end: str | None) -> str:
    """The lines of config.yaml from the line containing `start` up to `end`."""
    text = read("configs/config.yaml")
    part = text[text.index(start):]
    return part[:part.index(end)] if end else part


def tbl(key: str) -> pd.DataFrame:
    return pd.read_csv(TABLES / TABLE_FILES[key])


def status_line(log_path: Path) -> str:
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("EXECUTION STATUS"):
            return line.split(":", 1)[1].strip()
    return "not found"


def quality_table() -> list:
    v = tbl("quality_rules")
    pivot = v.pivot(index="rule_id", columns="scope", values="violation_pct")
    a = v[v.scope == "ALL"].set_index("rule_id")
    files = [c for c in pivot.columns if c != "ALL"]
    rows = []
    for rule in sorted(pivot.index, key=lambda r: (r == "ANY", r)):     # ANY last
        cells = [rule, escape(a.loc[rule, "name"]), f"{int(a.loc[rule, 'violations']):,}",
                 f"{pivot.loc[rule, 'ALL']:.3f}"]
        cells += [f"{pivot.loc[rule, f]:.3f}" for f in files]
        if rule == "ANY":
            cells = [f"<b>{c}</b>" for c in cells]
        rows.append(cells)
    d = tbl("duplicates").set_index("scope")
    rows.append(["DQ-08", "exact_duplicate_rows", f"{int(d.loc['ALL', 'duplicates']):,}",
                 f"{d.loc['ALL', 'duplicate_pct']:.3f}"]
                + [f"{int(d.loc[f, 'duplicates'])} rows" for f in files])
    header = ["Rule", "Name", "Rows", "% all"] + [f.replace("yellow_tripdata_", "")
                                                   .replace(".csv", "") for f in files]
    return table(header, rows, [14, 46, 22, 14, 16, 16, 16, 16])


def numeric_table() -> list:
    c = tbl("column_profile")
    c = c[c.scope == "ALL"]
    rows = [[mono(r["column"]), f"{int(r['missing']):,}", f"{int(r['negatives']):,}",
             f"{r['min']:,.2f}", f"{r['p1']:,.2f}", f"{r['p50']:,.2f}", f"{r['p99']:,.2f}",
             f"{r['max']:,.2f}"] for _, r in c.iterrows()]
    return table(["Column", "Missing", "Negative", "Min", "p1", "p50", "p99", "Max"],
                 rows, [38, 14, 19, 22, 16, 16, 16, 29])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    log_03 = LOG_03.read_text(encoding="utf-8")
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    v = tbl("quality_rules")
    any_all = v[(v.scope == "ALL") & (v.rule_id == "ANY")].iloc[0]
    total = int(any_all["rows"])
    bad = int(any_all["violations"])

    story = cover_page("Stage 03 - Data Understanding Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 03, Steps 1 - 9 (all completed)"),
        ("Result", f"{total:,} rows profiled read-only; 1,411,726 (2.988%) break DQ-01..07, "
                   f"{bad:,} ({any_all['violation_pct']:.3f}%) including DQ-09 added in Stage 04 "
                   f"(measured, not removed); tests: {passed_line}"),
        ("Next", "Stage 04 - Data Cleaning & Validation"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Data understanding</b> (CRISP-DM phase 2) means measuring the data before "
        "changing it. Every column is profiled, every code is checked against the data "
        "dictionary from Stage 01, and every data quality rule is <b>counted, not applied</b>. "
        "The data is <b>read only</b>: no row is changed or removed in this stage."))
    story.append(P("Why measure before cleaning", "h2"))
    story += bullets([
        "Cleaning thresholds written in Stage 01 were educated guesses. Measuring shows how "
        "many rows each rule would remove, so no rule silently throws away 30% of the data.",
        "Every later removal can be traced to a measured number and a written decision.",
        "Findings that no rule covers (e.g. an unknown code) are discovered here, not in "
        "production.",
    ])
    story.append(P("Rule life cycle", "h2"))
    story += code("proposed (Stage 01, written in data_requirements.md)\n"
                  "   --> measured (Stage 03, this guide: counted on all rows)\n"
                  "   --> approved (Stage 04: applied, bad rows moved to data/quarantine/)")
    story.append(P("Stage 03 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Add the understanding and data_quality sections to configs\\config.yaml",
        "Two new config sections: " + mono("understanding") + " (which columns to profile, "
        "how, and the output table names) and " + mono("data_quality") + " (the thresholds of "
        "rules DQ-01..DQ-08 from data_requirements.md).",
        ["<b>Config-driven:</b> the code never hard-codes a column name or a threshold. "
         "Changing $250 to $300 is a one-line config change.",
         "<b>Percentiles 0.1% .. 99.9%</b> show the tails, where the errors live; mean and "
         "standard deviation alone hide them.",
         mono("known_codes") + " is the data dictionary in machine form, so unknown codes "
         "can be found automatically.",
         mono("status: proposed") + " records that the rules are not yet approved; Stage 04 "
         "changes it after review."],
        files=[("configs\\config.yaml (Stage 03 sections)",
                config_part("# Stage 03 - Data Understanding", None))],
        result=[P("Config loads; existing tests still pass.")],
    )

    # ---- step 2
    story += step(
        2, "Create src\\nyc_taxi_fare\\analysis\\profiling.py",
        "A new subpackage " + mono("analysis\\") + " with the profiling functions: one view "
        "over the 4 Parquet files, numeric profiles, value counts and datetime profiles.",
        ["<b>One DuckDB view</b> (" + mono("trips") + ") over all 4 files: the 47.2 million "
         "rows are never loaded into RAM; DuckDB streams them.",
         "<b>GROUPING SETS</b> compute each file and ALL in a single pass, so a problem in "
         "one month is visible instead of averaged away.",
         "<b>FILTER</b> counts missing, zero and negative values in the same pass.",
         "<b>QUANTILE_CONT</b> gives exact percentiles.",
         "Missing values in value counts are labelled " + mono("<missing>") + " so they are "
         "never silently dropped.",
         mono("outside_file_month") + " checks that each pickup is in its file's month, "
         "which the time-based train/test split relies on."],
        files=[("src\\nyc_taxi_fare\\analysis\\__init__.py",
                read("src/nyc_taxi_fare/analysis/__init__.py")),
               ("src\\nyc_taxi_fare\\analysis\\profiling.py",
                read("src/nyc_taxi_fare/analysis/profiling.py"))],
        result=[P("Try-out on all 47,248,845 rows took 8.6 seconds and already showed the "
                  "key fare_amount numbers:")]
        + code("rows 47,248,845 | missing 0 | zeros 13,891 | negatives 17,153\n"
               "min -957.60 | mean 12.39 | max 429,496.72\n"
               "p0.1 2.50 | p1 3.50 | p50 9.00 | p99 52.00 | p99.9 80.00",
               "fare_amount, all files"),
    )

    # ---- step 3
    story += step(
        3, "Create src\\nyc_taxi_fare\\validation\\quality_rules.py",
        "Each rule DQ-01..DQ-07 becomes a small " + mono("Rule") + " object with a SQL "
        "<b>violation condition</b> built from the config thresholds. DQ-08 (exact duplicates) "
        "is a separate count.",
        ["<b>Violation, not validity:</b> each condition is true for a bad row, so the same "
         "SQL counts violations now and selects quarantine rows in Stage 04.",
         mono("COALESCE(..., TRUE)") + ": a missing value counts as a violation. Without it, "
         "SQL's NULL logic would let rows with missing values pass every rule.",
         "<b>ANY</b> (one rule or more) counts each bad row once; rules overlap, so the sum "
         "of rules is larger than the number of bad rows.",
         "<b>Frozen dataclass:</b> a rule cannot be changed by accident after it is built.",
         "<b>DQ-08</b> uses " + mono("SELECT DISTINCT *") + " on all columns, the most "
         "expensive check (about 32 s)."],
        files=[("src\\nyc_taxi_fare\\validation\\quality_rules.py",
                read("src/nyc_taxi_fare/validation/quality_rules.py"))],
        result=[P("Try-out on all rows: rules in 4.7 s, duplicates in 32 s; the numbers "
                  "match the final run in Step 6.")],
    )

    # ---- step 4
    story += step(
        4, "Create scripts\\run_stage_03_data_understanding.py",
        "The Stage 03 runner: profiles all columns, checks codes against the dictionary, "
        "measures the rules and writes 5 tables and the log.",
        ["<b>Setup checks the row count</b> against Stage 02 first: if the view does not see "
         "exactly the rows Stage 02 wrote, nothing else runs (UND-002).",
         "<b>DICT-nnn warnings</b> list every code not in the data dictionary with its row "
         "count, so a reviewer sees it in the log.",
         "<b>READ ONLY</b> is printed in the log header: this stage cannot change the data.",
         "Exit code 0 / 1, like Stages 00-02, so a scheduler can detect failure."],
        files=[("scripts\\run_stage_03_data_understanding.py",
                read("scripts/run_stage_03_data_understanding.py"))],
        extra=[P("What it does", "h2"),
               table(["Log stage", "Does", "Output"], [
                   ["1. Setup", "View over 4 Parquet files; row count = Stage 02", "-"],
                   ["2. Numeric", "12 columns: missing, zeros, negatives, min/max, 9 percentiles",
                    TABLE_FILES["column_profile"]],
                   ["3. Categorical", "5 columns: count and % per value; dictionary check",
                    TABLE_FILES["value_counts"]],
                   ["4. Datetime", "2 columns: range, missing, outside file month",
                    TABLE_FILES["datetime_profile"]],
                   ["5. Quality", "DQ-01..07 + ANY, DQ-08 duplicates",
                    TABLE_FILES["quality_rules"] + ", " + TABLE_FILES["duplicates"]],
                   ["6. Summary", "Tables written, totals", "log"],
               ], [26, 79, 60])],
        result=[P("Script created and syntax-checked; run in Step 6.")],
    )

    # ---- step 5
    story += step(
        5, "Create the tests",
        "Unit tests on tiny in-memory tables built from one known-good trip, and integration "
        "tests on the real Stage 03 tables.",
        [mono("trip_factory.py") + " builds a good trip and changes one field at a time, so "
         "every test shows exactly which value makes a row bad.",
         "<b>Each rule flags only its own bad trip</b> (7 parametrized runs): proves the rules "
         "do not overlap by mistake.",
         "Boundaries are <b>inclusive</b> ($2.50 and $250 are valid) and a missing value is a "
         "violation.",
         "Integration tests cross-check Stage 03 against Stage 02: the ALL row count must be "
         "the Stage 02 total, and ANY must lie between the largest rule and the sum of rules.",
         "<b>Change from the first plan:</b> the ANY test counts " + mono(" OR ") + " with "
         + mono(">=") + " instead of " + mono("==") + ", because DQ-01 itself contains OR "
         "(latitude OR longitude outside NYC)."],
        files=[("tests\\unit\\trip_factory.py", read("tests/unit/trip_factory.py")),
               ("tests\\unit\\test_profiling.py", read("tests/unit/test_profiling.py")),
               ("tests\\unit\\test_quality_rules.py", read("tests/unit/test_quality_rules.py")),
               ("tests\\integration\\test_understanding_tables.py",
                read("tests/integration/test_understanding_tables.py"))],
        result=code("69 passed, 4 skipped\n"
                    "SKIPPED [4] tests\\integration\\test_understanding_tables.py: "
                    "Stage 03 tables not found - run the data understanding first",
                    "Before the data understanding ran"),
    )

    # ---- step 6
    story += step(
        6, "Run the data understanding, all tests and the regression checks",
        "Profile the 47.2 million real rows, run every test (the 4 skipped integration tests "
        "now run) and rerun Stage 00 and Stage 01.",
        ["The real run proves the code works on all rows, not only on test tables.",
         "Regression checks prove the earlier stages still pass."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_03_data_understanding.py\n"
                   "python -m pytest tests -v\n"
                   "python scripts\\run_stage_00_environment_check.py\n"
                   "python scripts\\run_stage_01_business_check.py")],
        extra=[P("Numeric columns (all files)", "h2"), numeric_table(),
               P("Data quality rules, % of rows (measured, not applied)", "h2"), quality_table(),
               note("<b>DQ-09 row:</b> the first run measured DQ-01..07 only: ANY = 1,411,726 "
                    "(2.988%). DQ-09 (RatecodeID not 1/2/3/4/6) was approved at the start of "
                    "Stage 04 from the open questions in Step 7. Stage 03 was then rerun as a "
                    "regression check and its tables now include DQ-09: ANY = 1,453,791 "
                    "(3.077%). The log below is from that rerun."),
               note("<b>Test failure and fix:</b> the first test run gave 72 passed, 1 failed. "
                    "The value-count percentages summed to 99.99993 - 100.00005 instead of "
                    "exactly 100, because the CSV tables keep 6 significant digits. The data "
                    "was correct; the test tolerance was too strict for the saved precision "
                    "and was changed from 0.000001 to 0.001. Rerun: 73 passed."),
               table(["Regression check", "Result"],
                     [[k, status_line(p)] for k, p in LOGS_REGRESSION.items()], [60, 60])],
        result=code(log_03, "logs\\stage_03_data_understanding.log (complete, latest run)")
        + code(pytest_output, "pytest output (all tests, run while building this guide)"),
    )

    # ---- step 7
    story += step(
        7, "Write docs\\data_understanding_report.md",
        "A written report of every finding, with its numbers, its source table and a "
        "recommended decision for Stage 04.",
        ["Tables hold numbers; the report holds <b>meaning and decisions</b>. A reviewer can "
         "trace every future removed row to a measured number and a written reason.",
         "Open questions are listed instead of decided silently: nothing is added without "
         "approval."],
        extra=[P("Key findings", "h2"),
               table(["Finding", "Evidence", "Decision"], [
                   ["GPS missing or impossible", "772,525 pickups at (0, 0); DQ-01 = 870,884 "
                    "rows (1.843%)", "Approve DQ-01"],
                   ["Fare errors at both ends", "−$957.60 .. $429,496.72 (meter overflow, "
                    "~2^32 / 10,000)", "Approve DQ-02 ($2.50 - $250)"],
                   ["$52.00 at p99", "JFK flat fare, RatecodeID 2, 1.95% of trips",
                    "Keep: real pattern"],
                   ["Reversed / very long trips", "16,606 dropoffs outside the month; DQ-04 = "
                    "443,535", "Approve DQ-04"],
                   ["Pickups in file month", "DQ-07 = 0", "Split by month is clean"],
                   ["Unknown code", "RatecodeID 99: 1,342 rows (DICT-001)", "Open question Q-1"],
                   ["Negotiated fares", "RatecodeID 5: 140,377 rows", "Open question Q-2"],
                   ["Drift signal", "2015-01: 3.18% bad rows vs 2016: 2.92%", "Check after "
                    "cleaning"],
               ], [40, 80, 45]),
               note("<b>Open questions for Stage 04:</b> Q-1 drop RatecodeID 99, Q-2 drop "
                    "RatecodeID 5 (negotiated). Both would need a new rule DQ-09, which is "
                    "<b>not</b> added without approval.")],
        files=[("docs\\data_understanding_report.md", read("docs/data_understanding_report.md"))],
        result=[P("Report written; every number checked against the Stage 03 tables.")],
    )

    # ---- step 8
    story += step(
        8, "Update README.md",
        "Document Stage 03 in the README, and check the business documents against the "
        "measured data.",
        ["Documents must agree with the evidence. All 6 business documents were checked: "
         "thresholds, code lists and risks agree with the measurements, so none changed."],
        extra=[table(["File", "Change"], [
            ["README.md", "Stage 03 Done; Data Understanding section with the rule table and "
                          "key facts; folder tree; Setup step 9; Stage 03 guide listed"],
            ["docs\\business\\*.md", "Checked - no fact contradicted by the data, no change"],
        ], [45, 120])],
        files=[("README.md (complete, current)", read("README.md"))],
        result=[P("After the changes: 73 passed.")],
    )

    # ---- step 9
    story += step(
        9, "Build this PDF guide",
        "Create " + mono("scripts\\build_stage_03_guide.py") + " using the shared "
        + mono("pdf_guide.py") + " module, and run it.",
        ["The builder holds only Stage 03 content; layout comes from the shared module.",
         "The tables in this guide are read from the Stage 03 CSVs and the tests run during "
         "the build, so the numbers are always current."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\build_stage_03_guide.py")],
        result=[P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- structure
    tables_sorted = sorted(TABLE_FILES.values())
    tree_lines = [
        "nyc-taxi-fare-prediction\\",
        T + "configs\\config.yaml                     + understanding, data_quality",
        T + "docs\\",
        V + T + "data_understanding_report.md       NEW",
        V + L + "guides\\" + OUT.name,
        T + "logs\\stage_03_data_understanding.log",
        T + "reports\\tables\\",
    ]
    for i, name in enumerate(tables_sorted):
        tree_lines.append(V + (L if i == len(tables_sorted) - 1 else T) + name)
    tree_lines += [
        T + "scripts\\",
        V + T + "build_stage_03_guide.py",
        V + L + "run_stage_03_data_understanding.py",
        T + "src\\nyc_taxi_fare\\",
        V + T + "analysis\\__init__.py               NEW subpackage",
        V + T + "analysis\\profiling.py",
        V + L + "validation\\quality_rules.py",
        T + "tests\\",
        V + T + "integration\\test_understanding_tables.py",
        V + T + "unit\\test_profiling.py",
        V + T + "unit\\test_quality_rules.py",
        V + L + "unit\\trip_factory.py",
        L + "README.md                               Stage 03 section",
    ]
    story.append(P("New and changed files in Stage 03", "h1"))
    story += code("\n".join(tree_lines))
    story.append(PageBreak())

    story.append(P("Recreate Stage 03 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Step 1 - add understanding and data_quality to configs\\config.yaml\n"
        "# Steps 2-5 - create profiling.py, quality_rules.py, the runner and the tests\n\n"
        "# Step 6 - run\n"
        "python scripts\\run_stage_03_data_understanding.py\n"
        "python -m pytest tests -v\n"
        "python scripts\\run_stage_00_environment_check.py\n"
        "python scripts\\run_stage_01_business_check.py\n\n"
        "# Steps 7-8 - write docs\\data_understanding_report.md, update README.md\n\n"
        "# Step 9 - build the guide\n"
        "python scripts\\build_stage_03_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Measure before you clean", "2.99% of rows break a rule - known before any row is "
                                     "removed"],
        ["Look at the tails, not the mean", "Mean fare $12.39 hides −$957 and $429,497; "
                                            "percentiles show them"],
        ["Profile per file and in total", "2015-01 has more GPS and passenger errors than "
                                          "2016 (drift signal)"],
        ["Treat missing as a violation", "COALESCE(..., TRUE) stops NULLs passing every rule"],
        ["Know the business behind a number", "$2.50 is the flag drop, $52 the JFK flat fare"],
        ["Test tolerance must match stored precision", "6-digit CSV values do not sum to "
                                                       "exactly 100"],
    ], [60, 105])

    story.append(P("Next: Stage 04 - Data Cleaning & Validation", "h1"))
    story += bullets([
        "Decide the open questions Q-1 / Q-2 (RatecodeID 99 and 5).",
        "Change data_quality.status from proposed to approved.",
        "Apply DQ-01..DQ-08: clean rows to data\\processed\\, rejected rows with their rule "
        "IDs to data\\quarantine\\.",
        "Verify: clean + quarantined = 47,248,845 (no row lost).",
        "Guide: 04_NYC_Taxi_Data_Cleaning_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 03 - Data Understanding Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
