"""Build docs/guides/04_NYC_Taxi_Data_Cleaning_Guide.pdf (Stage 04, Steps 1-7).

All code, logs and result tables are read from the project files, and the
tests are run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_04_guide.py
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
from nyc_taxi_fare.validation.quality_rules import build_rules  # noqa: E402

OUT = ROOT / "docs" / "guides" / "04_NYC_Taxi_Data_Cleaning_Guide.pdf"
LOG_04 = ROOT / "logs" / "stage_04_data_cleaning.log"
LOGS_REGRESSION = {"Stage 00": ROOT / "logs" / "stage_00_environment_check.log",
                   "Stage 01": ROOT / "logs" / "stage_01_business_check.log",
                   "Stage 03": ROOT / "logs" / "stage_03_data_understanding.log"}
GUIDE_DATE = "2026-12-07"

CFG = load_config()
SUMMARY = get_path(CFG, "tables") / CFG["cleaning"]["output_table"]

STEPS = [
    "Decide the open questions, add DQ-09, approve the rules",
    r"Create src\nyc_taxi_fare\cleaning\apply_rules.py (try-out on one month)",
    "Sort clean rows by pickup time; create the Stage 04 runner",
    "Create tests (7 unit, 11 integration runs)",
    "Run the cleaning on all data, all tests and regression checks",
    "Fix the slowdown and make the Stage 03 numbers consistent; update README",
    "Build this PDF guide",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def config_part(start: str) -> str:
    text = read("configs/config.yaml")
    return text[text.index(start):]


def status_line(log_path: Path) -> str:
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("EXECUTION STATUS"):
            return line.split(":", 1)[1].strip()
    return "not found"


def results_table(s: pd.DataFrame) -> list:
    rows = [[r.source_file.replace(".parquet", ""), f"{r.input_rows:,}", f"{r.clean_rows:,}",
             f"{r.quarantine_rows:,}", f"{r.quarantine_pct:.2f}%", f"{r.clean_mb:.0f} MB",
             f"{r.seconds:.1f} s"] for r in s.itertuples()]
    t = s[["input_rows", "clean_rows", "quarantine_rows"]].sum()
    rows.append(["<b>Total</b>", f"<b>{t.input_rows:,}</b>", f"<b>{t.clean_rows:,}</b>",
                 f"<b>{t.quarantine_rows:,}</b>",
                 f"<b>{t.quarantine_rows / t.input_rows * 100:.2f}%</b>",
                 f"<b>{s.clean_mb.sum():.0f} MB</b>", f"<b>{s.seconds.sum():.1f} s</b>"])
    return table(["File", "Input", "Clean", "Quarantined", "%", "Clean file", "Time"],
                 rows, [40, 23, 23, 22, 15, 20, 17])


def rule_table(s: pd.DataFrame) -> list:
    names = {r.rule_id: escape(r.description) for r in build_rules(CFG["data_quality"])}
    names["DQ-08"] = "Extra copies of identical rows (first copy kept)"
    rule_cols = sorted(c for c in s.columns if c.startswith("DQ-"))
    total = int(s.input_rows.sum())
    rows = [[c, names[c], f"{int(s[c].sum()):,}", f"{s[c].sum() / total * 100:.3f}%"]
            for c in rule_cols]
    return table(["Rule", "Description", "Rows", "%"], rows, [14, 116, 20, 15])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    s = pd.read_csv(SUMMARY)
    total_in, clean, quar = (int(s.input_rows.sum()), int(s.clean_rows.sum()),
                             int(s.quarantine_rows.sum()))

    story = cover_page("Stage 04 - Data Cleaning Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 04, Steps 1 - 7 (all completed)"),
        ("Result", f"{total_in:,} rows in; {clean:,} clean ({clean / total_in:.3%}); "
                   f"{quar:,} quarantined; 0 lost; tests: {passed_line}"),
        ("Next", "Stage 05 - Exploratory Data Analysis"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Data cleaning</b> applies the rules that Stage 03 measured and that were approved "
        "after review. The principle is <b>quarantine, never delete</b>: every input row ends "
        "up in exactly one place - the clean data, or the quarantine with the list of rules it "
        "broke - and the two are reconciled against the input."))
    story += code("data\\interim\\<month>.parquet   (Stage 02, never changed)\n"
                  "        |  same Rule objects Stage 03 measured (quality_rules.build_rules)\n"
                  "        v\n"
                  "  each row -> failed_rules = [ids of the rules it breaks] (+ DQ-08 for extra copies)\n"
                  "        |\n"
                  "        +-- failed_rules = []  --> data\\processed\\<month>.parquet  (sorted by pickup)\n"
                  "        +-- failed_rules <> [] --> data\\quarantine\\<month>_quarantine.parquet\n"
                  "  check: clean + quarantine = input   (else nothing is written)")
    story.append(P("Stage 04 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(x), DONE] for i, x in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Decide the open questions, add DQ-09, approve the rules",
        "The two open questions from the Stage 03 report were decided (both approved), a new "
        "rule DQ-09 was added, and " + mono("data_quality.status") + " changed from "
        + mono("proposed") + " to " + mono("approved") + ".",
        ["<b>Q-1:</b> RatecodeID 99 is not in the data dictionary (1,342 rows) - its meaning "
         "is unknown.",
         "<b>Q-2:</b> RatecodeID 5 is a negotiated fare (140,377 rows) - a price agreed by "
         "hand cannot be predicted from the trip.",
         "<b>Allow-list, not block-list:</b> DQ-09 keeps codes 1, 2, 3, 4, 6. Any code never "
         "seen before is removed without anyone naming it.",
         "<b>Approval in config:</b> the runner refuses to clean with rules nobody reviewed "
         "(CLN-001).",
         "Expected effect from the Stage 03 counts: 140,377 + 1,342 = 141,719 rows. The real "
         "run in Step 5 removed exactly 141,719 for DQ-09."],
        files=[("configs\\config.yaml (data_quality and cleaning sections)",
                config_part("# ------------------------------------------------------------\n"
                            "# Data quality rules")),
               ("src\\nyc_taxi_fare\\validation\\quality_rules.py (DQ-09 added)",
                read("src/nyc_taxi_fare/validation/quality_rules.py"))],
        extra=[table(["File", "Change"], [
            ["config.yaml", "status approved; allowed_ratecodes: [1, 2, 3, 4, 6]"],
            ["quality_rules.py", "Rule DQ-09 ratecode_not_predictable"],
            ["test_quality_rules.py", "DQ-09 bad trip; allow-list test (1, 2 pass; 5, 99 break)"],
            ["data_requirements.md", "DQ-09 row and the approval note"],
            ["data_understanding_report.md", "Decision recorded under the open questions"],
        ], [50, 115])],
        result=[P("78 passed (73 + 1 DQ-09 bad trip + 4 allow-list runs); Stage 01 check "
                  "SUCCESS.")],
    )

    # ---- step 2
    story += step(
        2, "Create src\\nyc_taxi_fare\\cleaning\\apply_rules.py",
        "A new subpackage " + mono("cleaning\\") + ". " + mono("clean_file()") + " splits one "
        "interim file into a clean file and a quarantine file and returns a "
        + mono("CleaningResult") + ".",
        ["<b>Same rules as Stage 03:</b> the Rule objects are reused, so the measured counts "
         "and the removed counts cannot disagree.",
         mono("failed_rules") + ": one CASE per rule gives its id or NULL; "
         + mono("list_distinct") + " drops the NULLs and " + mono("list_sort") + " fixes the "
         "order, e.g. ['DQ-01', 'DQ-05'].",
         "<b>DQ-08:</b> " + mono("ROW_NUMBER() OVER (PARTITION BY all columns)") + " numbers "
         "identical rows; copy 1 is judged like any row, copies 2+ get 'DQ-08'.",
         "<b>Temporary table:</b> clean and quarantine are both written from the same flagged "
         "rows, so they are guaranteed to be consistent.",
         "<b>.tmp then rename</b>, and the files are renamed only after clean + quarantine = "
         "input; otherwise the .tmp files are deleted and an error is raised."],
        files=[("src\\nyc_taxi_fare\\cleaning\\__init__.py",
                read("src/nyc_taxi_fare/cleaning/__init__.py")),
               ("src\\nyc_taxi_fare\\cleaning\\apply_rules.py (final version)",
                read("src/nyc_taxi_fare/cleaning/apply_rules.py"))],
        result=code("input        10,906,858\n"
                    "clean        10,577,913\n"
                    "quarantine      328,945  (3.016%)\n"
                    "reconciled True   time 10.9 s\n"
                    "DQ-01..DQ-07 equal the Stage 03 counts for 2016-01 exactly\n"
                    "319,312 (Stage 03 ANY) + 9,633 (DQ-09 only) = 328,945\n\n"
                    "most common failed_rules:  DQ-01 161,676 | DQ-04 41,559 | DQ-06 33,407 |\n"
                    "  DQ-01+DQ-04+DQ-05 15,448 | DQ-04+DQ-05 15,343 | DQ-09 9,633",
                    "Try-out on the real 2016-01 file (scratchpad output, deleted afterwards)"),
    )

    # ---- step 3
    story += step(
        3, "Sort clean rows by pickup time; create the Stage 04 runner",
        "One line in " + mono("apply_rules.py") + " sorts the clean rows, and "
        + mono("scripts\\run_stage_04_data_cleaning.py") + " runs the whole stage.",
        ["<b>Why sort:</b> the try-out clean file was 230 MB, bigger than its 204 MB input, "
         "because the duplicate check shuffles rows and shuffled rows compress worse. Sorted: "
         "194 MB, 0 rows out of order, +1.7 s.",
         "Sorted files also make the time-range queries of Stages 05-06 faster.",
         "<b>Setup refuses to run</b> unless the rules are approved and all inputs exist.",
         "<b>Verification reads the written files</b>, not the in-memory counts: row totals "
         "against Stage 02, the same rules re-run on the clean files (must be 0), and an exact "
         "duplicate check (must be 0).",
         "The final runner (shown here) already contains the Step 6 fix: one process per "
         "file."],
        files=[("scripts\\run_stage_04_data_cleaning.py (final version)",
                read("scripts/run_stage_04_data_cleaning.py"))],
        extra=[P("What it does", "h2"),
               table(["Log stage", "Does", "Error codes"], [
                   ["1. Setup", "Rule status, inputs, every rule with its description",
                    "CLN-001 not approved, CLN-002 input missing"],
                   ["2. Cleaning", "Each file: input, clean, quarantined, reconciled, time",
                    "CLN-900 DuckDB error or no reconcile"],
                   ["3. Verification", "Totals = Stage 02; rules on clean = 0; duplicates = 0",
                    "VER-001, VER-002, VER-003"],
                   ["4. Rule counts", "Rows per rule; stage_04_cleaning_summary.csv", "-"],
                   ["5. Summary", "Final banner incl. ROWS LOST (must be 0)", "-"],
               ], [28, 82, 55])],
        result=[P("Sorted try-out: 194 MB, 0 rows out of pickup order, reconciled. Runner "
                  "syntax-checked; 78 passed.")],
    )

    # ---- step 4
    story += step(
        4, "Create the tests",
        "Unit tests on tiny Parquet files built with " + mono("trip_factory") + ", and "
        "integration tests on the real Stage 04 output.",
        ["Every behaviour is proven on rows whose correct answer is known: one bad rule, two "
         "bad rules, three identical copies, unsorted input.",
         "The integration tests compare three independent sources: the files on disk, the "
         "summary table and the Stage 02 totals.",
         "They are skipped until the cleaning has run, then run automatically."],
        files=[("tests\\unit\\test_apply_rules.py", read("tests/unit/test_apply_rules.py")),
               ("tests\\integration\\test_processed_data.py",
                read("tests/integration/test_processed_data.py"))],
        result=code("85 passed, 11 skipped\n"
                    "SKIPPED [11] tests\\integration\\test_processed_data.py: "
                    "Stage 04 output not found - run the data cleaning first",
                    "Before the cleaning ran"),
    )

    # ---- step 5
    story += step(
        5, "Run the cleaning, all tests and the regression checks",
        "Clean all 47.2 million rows, run every test (the 11 skipped tests now run) and "
        "rerun Stages 00, 01 and 03.",
        ["The real run proves the code on all rows; the regression checks prove nothing "
         "earlier broke."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_04_data_cleaning.py\n"
                   "python -m pytest tests -v\n"
                   "python scripts\\run_stage_00_environment_check.py\n"
                   "python scripts\\run_stage_01_business_check.py\n"
                   "python scripts\\run_stage_03_data_understanding.py")],
        extra=[P("Results per file (latest run)", "h2"), results_table(s),
               P("Rows per rule (a row can break several rules)", "h2"), rule_table(s),
               note("<b>Cross-checks:</b> DQ-01..DQ-08 equal the Stage 03 measurements exactly; "
                    "DQ-09 = 141,719 as predicted; the 1,453,791 quarantined rows equal the "
                    "Stage 03 ANY including DQ-09, so all 386 duplicate copies also broke "
                    "another rule."),
               table(["Regression check", "Result"],
                     [[k, status_line(p)] for k, p in LOGS_REGRESSION.items()], [60, 60])],
        result=code(LOG_04.read_text(encoding="utf-8"),
                    "logs\\stage_04_data_cleaning.log (complete, latest run)")
        + code(SUMMARY.read_text(encoding="utf-8"),
               "reports\\tables\\stage_04_cleaning_summary.csv")
        + code(pytest_output, "pytest output (all tests, run while building this guide)"),
    )

    # ---- step 6
    story += step(
        6, "Fix the slowdown and make the Stage 03 numbers consistent; update README",
        "Two problems found in Step 5 were fixed, then the README was updated.",
        ["<b>Measure before fixing:</b> the first idea (a new DuckDB connection per file) was "
         "tested and did not help, so it was not kept as the fix.",
         "<b>Documents must match the data:</b> the Stage 03 tables are regenerated on every "
         "run, so after DQ-09 they show a different ANY than the documents did."],
        extra=[P("Problem 1: each file was slower than the one before", "h2"),
               table(["Attempt", "Times per file", "Total"], [
                   ["One shared connection (first run)", "15.8 / 25.4 / 31.8 / 41.7 s", "189.6 s"],
                   ["New connection per file", "23.3 / 35.9 / 44.4 / 53.8 s - no better",
                    "249.4 s"],
                   ["Probe: same file 3x in one process", "12.2 / 23.1 / 27.4 s", "-"],
                   ["Probe: one file in a new process", "12-14 s every time", "-"],
                   ["<b>Fix: new process per file</b>", "<b>15.4 / 12.3 / 12.9 / 14.2 s</b>",
                    "<b>97.7 s</b>"],
               ], [62, 75, 28]),
               P("Cause: memory inside the long-lived Python process fragments (the PC kept "
                 "12.4 GB free). Fix: " + mono("ProcessPoolExecutor(max_workers=1, "
                                              "max_tasks_per_child=1)") + " cleans each file in "
                 "a fresh process. All row and rule counts were identical before and after; "
                 "only file sizes moved by 0.1 MB (compression)."),
               P("Problem 2: two different 'ANY' numbers for Stage 03", "h2"),
               P("The Stage 03 regression run used all 9 rules and rewrote its tables with ANY = "
                 "1,453,791 (3.077%), while README, report and guide 03 showed the original "
                 "DQ-01..07 figure 1,411,726 (2.988%). Both are correct; the documents now show "
                 "both, and guide 03 was rebuilt with an explanatory note."),
               table(["File", "Change"], [
                   ["run_stage_04_data_cleaning.py", "One process per file (_clean_in_child)"],
                   ["README.md", "Stage 03 table with both ANY numbers and DQ-09; Stage 04 Done; "
                                 "Data Cleaning section; Setup step 10; guide 04 listed"],
                   ["data_understanding_report.md", "Update note in section 6"],
                   ["build_stage_03_guide.py + guide 03", "ANY sorted last, DQ-09 note; rebuilt"],
               ], [55, 110])],
        files=[("README.md (complete, current)", read("README.md"))],
        result=[P("96 passed; Stage 00 and Stage 01 SUCCESS; guide 03 rebuilt.")],
    )

    # ---- step 7
    story += step(
        7, "Build this PDF guide",
        "Create " + mono("scripts\\build_stage_04_guide.py") + " using the shared "
        + mono("pdf_guide.py") + " module, and run it.",
        ["The tables are read from the summary CSV and the tests run during the build, so "
         "the numbers are always current."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\build_stage_04_guide.py")],
        result=[P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- structure
    mb = 1024 ** 2
    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 status approved, DQ-09, cleaning section",
            T + "data\\"]
    for folder, last in (("processed", False), ("quarantine", True)):
        files = sorted((ROOT / "data" / folder).glob("*.parquet"))
        tree.append(V + (L if last else T) + f"{folder}\\")
        pre = V + ("    " if last else V)
        for i, p in enumerate(files):
            tree.append(pre + (L if i == len(files) - 1 else T)
                        + f"{p.name:<44}{p.stat().st_size / mb:>5.0f} MB")
    tree += [
        T + "docs\\business\\data_requirements.md   + DQ-09",
        T + "docs\\guides\\" + OUT.name,
        T + "logs\\stage_04_data_cleaning.log",
        T + "reports\\tables\\stage_04_cleaning_summary.csv",
        T + "scripts\\",
        V + T + "build_stage_04_guide.py",
        V + L + "run_stage_04_data_cleaning.py",
        T + "src\\nyc_taxi_fare\\",
        V + T + "cleaning\\__init__.py               NEW subpackage",
        V + T + "cleaning\\apply_rules.py",
        V + L + "validation\\quality_rules.py        + DQ-09",
        T + "tests\\",
        V + T + "integration\\test_processed_data.py",
        V + T + "unit\\test_apply_rules.py",
        V + L + "unit\\test_quality_rules.py         + DQ-09 tests",
        L + "README.md                           Stage 04 section",
    ]
    story.append(P("New and changed files in Stage 04", "h1"))
    story += code("\n".join(tree))
    story.append(PageBreak())

    story.append(P("Recreate Stage 04 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Step 1 - approve the rules, add DQ-09 (config.yaml, quality_rules.py)\n"
        "# Steps 2-4 - create apply_rules.py, the runner and the tests\n\n"
        "# Step 5 - run\n"
        "python scripts\\run_stage_04_data_cleaning.py\n"
        "python -m pytest tests -v\n"
        "python scripts\\run_stage_00_environment_check.py\n"
        "python scripts\\run_stage_01_business_check.py\n"
        "python scripts\\run_stage_03_data_understanding.py\n\n"
        "# Step 7 - build the guide\n"
        "python scripts\\build_stage_04_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Quarantine, never delete", "Every removed row keeps its reasons and can be reviewed"],
        ["Measure and clean with the same code", "DQ-01..08 removed exactly what Stage 03 "
                                                 "measured"],
        ["Allow-lists beat block-lists", "Unknown future codes are caught automatically"],
        ["Verify the written files", "Rules re-run on data/processed find 0 violations"],
        ["Test a fix before keeping it", "A new connection per file did not help; a new "
                                         "process did"],
        ["Regenerated outputs change documents", "Rerunning Stage 03 after DQ-09 changed its "
                                                 "ANY number"],
    ], [60, 105])

    story.append(P("Next: Stage 05 - Exploratory Data Analysis", "h1"))
    story += bullets([
        "Use only the training months (Jan-Feb 2016) for EDA, so the test month (Mar 2016) "
        "stays unseen.",
        "How fare depends on distance, time of day, day of week, passengers and location "
        "(airports, Manhattan).",
        "Check risk R-1: does removing GPS-zero trips bias any time or vendor group?",
        "Compare Jan 2015 with Jan 2016 (drift).",
        "Charts in reports\\figures\\; guide: 05_NYC_Taxi_Exploratory_Data_Analysis_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 04 - Data Cleaning Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
