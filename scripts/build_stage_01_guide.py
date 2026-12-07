"""Build docs/guides/01_NYC_Taxi_Business_Understanding_Guide.pdf (Stage 01, Steps 1-13).

All documents, code and log text are read from the project files, and the
tests are run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_01_guide.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "01_NYC_Taxi_Business_Understanding_Guide.pdf"
LOG_01 = ROOT / "logs" / "stage_01_business_check.log"
LOG_00 = ROOT / "logs" / "stage_00_environment_check.log"
GUIDE_DATE = "2026-12-07"

STEPS = [
    r"Create docs\business\problem_statement.md",
    r"Create docs\business\stakeholders.md",
    r"Create docs\business\kpis_and_metrics.md",
    r"Create docs\business\data_requirements.md",
    r"Create docs\business\assumptions_and_risks.md",
    r"Create docs\business\project_plan.md",
    r"Add the business section to configs\config.yaml",
    r"Create src\nyc_taxi_fare\validation\schema.py",
    r"Create scripts\run_stage_01_business_check.py",
    "Create tests (15 unit + 5 integration runs)",
    "Run tests, Stage 01 check and Stage 00 regression check",
    "Update README.md",
    "Build this PDF guide (shared pdf_guide.py module)",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def doc_step(num: int, name: str, title: str, what: str, why: list[str], extra=()) -> list:
    """A step whose result is one business document shown in full."""
    return step(num, f"Create docs\\business\\{name}", what, why,
                files=[(f"docs\\business\\{name}", read(f"docs/business/{name}"))],
                commands=[("PowerShell (from the project root; paste the content and save)",
                           f"New-Item -ItemType File docs\\business\\{name}\n"
                           f"code docs\\business\\{name}")],
                extra=extra,
                result=[P(f"{escape(title)} written to " + mono(f"docs\\business\\{name}") + ".")])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    log_01 = LOG_01.read_text(encoding="utf-8")
    regression = "\n".join(
        ln for ln in LOG_00.read_text(encoding="utf-8").splitlines()
        if any(k in ln for k in ("business_docs", "Folders Checked", "Folders Missing",
                                 "EXECUTION STATUS")))

    story = cover_page("Stage 01 - Business Understanding Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 01, Steps 1 - 13 (all completed)"),
        ("Result", "33/33 tests passed, business check SUCCESS, milestone M1 met"),
        ("Next", "Stage 02 - Data Ingestion"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Stage 01 (Business Understanding)</b> is where a data science team agrees with the "
        "business on <b>what</b> is being built and <b>how success will be measured</b>, "
        "before any analysis code is written. It produces documents, not models. Many real "
        "projects fail here, by solving the wrong problem."))
    story.append(P(
        "It is the first phase of <b>CRISP-DM</b> (Cross-Industry Standard Process for Data "
        "Mining), the most widely used data science methodology."))
    story.append(P("What this stage produced", "h2"))
    story += bullets([
        "<b>6 business documents</b> in " + mono("docs\\business\\") + ": problem, "
        "stakeholders, KPIs, data requirements, risks, plan.",
        "The <b>decisions copied into config.yaml</b>, so later stages read them instead of "
        "retyping them.",
        "A reusable <b>schema module</b> and a <b>check script</b> that proves the documents, "
        "config and raw files agree (no leakage, all 19 columns accounted for).",
        "An important discovery: the 2015 file names a column " + mono("RateCodeID") + ", "
        "the 2016 files " + mono("RatecodeID") + ".",
    ])
    story.append(P("Stage 01 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- steps 1-6: documents
    story += doc_step(
        1, "problem_statement.md", "The problem statement",
        "The one-page document that defines the project. Everything else in Stage 01 builds on it.",
        ["A manager reads this page and decides 'yes, build it'.",
         "It fixes <b>what</b> we predict (fare_amount), <b>when</b> (at booking, before the "
         "ride), <b>with what</b> (only booking-time information) and what is out of scope.",
         "<b>Section 4 is the most important part:</b> " + mono("trip_distance") + " is the "
         "distance actually driven, only known after the ride. Using it would be <b>data "
         "leakage</b>: the model would look perfect in testing and fail in real use. Distance "
         "will instead be estimated from the coordinates (Stage 06).",
         "<b>Section 5</b> keeps the target honest: tips, tolls and surcharges are not "
         "controlled by the meter, so only fare_amount is predicted.",
         "<b>Section 8</b> splits data by time (train Jan-Feb 2016, test Mar 2016). A random "
         "split would let the model 'see the future', another form of leakage."])

    story += doc_step(
        2, "stakeholders.md", "The stakeholder map",
        "Everyone involved: who asked for the project, who uses the result, who builds it "
        "and who is affected.",
        ["A model nobody uses has no value; you must know <b>who uses the prediction and how</b>.",
         "Different people need different outputs: a revenue number, an API, a simple price.",
         "It shows who to ask and who approves each stage.",
         "<b>Section 2</b> drives later design: 'estimate in milliseconds' means the model must "
         "be fast (Stage 07); 'compare estimate with the real fare' is the basis of monitoring "
         "(Stage 10).",
         "This is a portfolio project, so the roles are realistic examples, not real people."])

    story += doc_step(
        3, "kpis_and_metrics.md", "The KPIs and success metrics",
        "Exactly how success is measured, with numbers. Every later stage is judged against it.",
        ["'Make a good model' cannot be tested; 'MAE <= $2.00' can.",
         "It separates <b>business KPIs</b> (what managers care about: customers and money) "
         "from <b>model metrics</b> (what data scientists optimise: prediction error).",
         "Targets are set <b>before</b> modeling, so nobody can move the goalposts after "
         "seeing results.",
         "<b>MAE</b> is the primary metric because it is in dollars: 'on average we are off "
         "by $1.80' is clear to a manager.",
         "Over- and under-estimates are tracked separately because their business cost differs.",
         "Results are reported <b>by segment</b> (short, long, airport, time of day), so weak "
         "spots cannot hide behind a good average."])

    story += doc_step(
        4, "data_requirements.md", "The data requirements",
        "Every one of the 19 columns: its meaning and whether it may be used to predict the fare.",
        ["It is the contract between data science and data engineering.",
         "It puts the <b>leakage rule in writing</b>: every column is FEATURE, TARGET, CLEANING "
         "or FORBIDDEN.",
         "It records data quality rules (DQ-01 to DQ-08) <b>before</b> looking at the data, so "
         "cleaning in Stage 04 follows agreed rules, not ad-hoc decisions.",
         "DQ-02's $2.50 minimum was the NYC flag-drop fare in 2015-2016; DQ-01's box covers the "
         "five boroughs and the airports.",
         "<b>Section 5</b> is an honest limitation: TLC data has coordinates only until mid-2016."],
        extra=[note("<b>Discovery:</b> before writing this document, the real header line of "
                    "each CSV was read. The 2015 file names a column " + mono("RateCodeID")
                    + "; the 2016 files call it " + mono("RatecodeID") + ". Without this check, "
                    "combining the files in Stage 02 would silently create two columns. "
                    "Command used:"),
               code('Get-ChildItem data\\raw -Filter *.csv | ForEach-Object {\n'
                    '    "== " + $_.Name; Get-Content $_.FullName -TotalCount 1\n'
                    '}', "PowerShell (reads only the first line of each file)")])

    story += doc_step(
        5, "assumptions_and_risks.md", "The assumptions and risk register",
        "What we assume to be true, what could go wrong, how likely and harmful each risk "
        "is, and what we will do about it.",
        ["Writing assumptions down means that when one proves false, everyone understands "
         "why results changed.",
         "A <b>risk register</b> is standard in company project management.",
         "Each risk has a concrete mitigation, usually in a named stage.",
         "<b>R-01 (leakage)</b> and <b>R-03 (bad data)</b> are the biggest risks; both get "
         "automated checks.",
         "<b>R-04 is 'Certain'</b> because it was found in the real headers (Step 4).",
         "Closed risks are marked, never deleted, which keeps an audit trail."])

    story += doc_step(
        6, "project_plan.md", "The project plan",
        "Every stage with its deliverables, estimated effort, milestones and a Definition of Done.",
        ["Managers approve projects based on a plan: what will be delivered and roughly when.",
         "The <b>Definition of Done</b> stops 'almost finished' work: a stage is complete only "
         "when its checklist is.",
         "<b>CRISP-DM</b> is named because interviewers ask which methodology you follow.",
         "Effort is given in days, not fake calendar dates.",
         "The <b>Go / No-Go</b> decision plans for the case where the model is not good enough."])

    # ---- step 7: config
    story += step(
        7, "Add the business section to configs\\config.yaml",
        "Copy the <b>decisions</b> from the documents (column usage, renames, KPI targets, "
        "data split) into config.yaml, plus a new path " + mono("business_docs") + ".",
        ["Documents are for <b>people</b>; config is for <b>code</b>. Later stages must use "
         "exactly the agreed rules without retyping them.",
         "Stage 02 reads " + mono("column_renames") + " to fix RateCodeID; Stage 06 reads "
         + mono("columns.feature") + " and refuses forbidden columns; Stage 08 reads the "
         "targets to report PASS or FAIL.",
         "Percentages are stored as fractions (0.80, not 80), the standard in code.",
         "The data quality rules (DQ-01..08) are added in Stage 04, after Stage 03 has checked "
         "the thresholds against the real data."],
        files=[("configs\\config.yaml (complete, current)", read("configs/config.yaml"))],
        result=code("Sections: ['project', 'paths', 'raw_data', 'logging', 'business']\n"
                    "Paths: 11\n"
                    "{'feature': 6, 'target': 1, 'cleaning': 6, 'forbidden': 6} total 19\n"
                    "Stage 00 tests: 13 passed (the new section broke nothing)"),
    )

    # ---- step 8: schema module
    story += step(
        8, "Create src\\nyc_taxi_fare\\validation\\schema.py",
        "A new subpackage " + mono("validation\\") + " with " + mono("schema.py") + ": small, "
        "reusable functions to read CSV headers and check column names.",
        ["The logic is needed again later (Stage 02 renames columns, Stage 06 blocks forbidden "
         "columns), so it lives in src\\ and is tested once.",
         "Every function is <b>pure</b>: inputs in, result out, no printing. That makes each "
         "one easy to test; the runner decides what to log.",
         mono('encoding="utf-8-sig"') + " removes an invisible byte-order mark (BOM) that some "
         "CSV files start with; " + mono("newline=\"\"") + " with csv.reader handles quoted "
         "names; " + mono(".strip()") + " removes hidden spaces."],
        files=[("src\\nyc_taxi_fare\\validation\\__init__.py",
                read("src/nyc_taxi_fare/validation/__init__.py")),
               ("src\\nyc_taxi_fare\\validation\\schema.py",
                read("src/nyc_taxi_fare/validation/schema.py"))],
        extra=[P("Functions", "h2"),
               table(["Function", "Does", "Used in"], [
                   ["read_csv_header()", "Reads only line 1 of a CSV, instantly", "01, 02"],
                   ["standardise_columns()", "Fixes known name differences", "01, 02"],
                   ["classified_columns()", "Lists every column from the 4 usage classes", "01"],
                   ["find_duplicate_classifications()", "Finds a column put in two classes", "01"],
                   ["compare_columns()", "Finds missing and unknown columns", "01, 02"],
                   ["find_leakage()", "Finds forbidden/target columns among features", "01, 06"],
               ], [55, 85, 25])],
        result=code("Classified columns : 19\n"
                    "Duplicates         : []\n"
                    "Leakage            : []\n"
                    "yellow_tripdata_2015-01.csv: 19 cols, renamed=['RateCodeID'], missing=[], unexpected=[]\n"
                    "yellow_tripdata_2016-01.csv: 19 cols, renamed=[], missing=[], unexpected=[]\n"
                    "yellow_tripdata_2016-02.csv: 19 cols, renamed=[], missing=[], unexpected=[]\n"
                    "yellow_tripdata_2016-03.csv: 19 cols, renamed=[], missing=[], unexpected=[]",
                    "Try-out on the real files (temporary script)"),
    )

    # ---- step 9: runner
    story += step(
        9, "Create scripts\\run_stage_01_business_check.py",
        "The Stage 01 runner: checks that the business understanding is complete and "
        "consistent, and writes " + mono("logs\\stage_01_business_check.log") + ".",
        ["Documents can contain mistakes: a forgotten column, a wrong target, a test file also "
         "used for training. The script catches them automatically before Stage 02.",
         "The log is the proof that milestone <b>M1</b> is met.",
         "<b>The leakage check enforces risk R-01:</b> if an after-ride column is ever moved "
         "into the feature list, the script fails.",
         "The split-overlap check stops the test month from also being used for training.",
         "<b>Fix made here:</b> the final LEAKAGE CHECK line originally followed the whole "
         "config result; " + mono("check_config()") + " now returns leakage separately, so "
         "an unrelated problem cannot show as leakage."],
        files=[("scripts\\run_stage_01_business_check.py",
                read("scripts/run_stage_01_business_check.py"))],
        extra=[P("What it checks", "h2"),
               table(["Log stage", "Checks", "Codes"], [
                   ["1. Business documents", "All 6 exist, not empty, start with '# Title'", "DOC-"],
                   ["2. Config consistency", "No double classification, target in target class, "
                    "no leakage, KPI rates 0-1, split files known and not overlapping", "CFG-"],
                   ["3. Raw data schema", "Each CSV has exactly the 19 classified columns after "
                    "renaming", "SCH-"],
                   ["4. Business summary", "Agreed target, KPIs and split written to the log", "-"],
               ], [40, 105, 20])],
        result=[P("Script created and syntax-checked. It was run in Step 11.")],
    )

    # ---- step 10: tests
    story += step(
        10, "Create the tests",
        "Three new test files, including the project's first <b>integration test</b>.",
        ["<b>Unit tests</b> check one function alone with fake data: milliseconds, never break "
         "because of data.",
         "<b>Integration tests</b> check that parts work together with real inputs: "
         "config.yaml + schema.py + the real CSV files.",
         mono("@pytest.mark.parametrize") + " runs one test per file, so a failure names the file.",
         mono("pytest.skip") + ": without the 7 GB of data (e.g. a fresh clone) the "
         "integration tests are skipped with a reason instead of failing.",
         "The last integration test also checks column <b>order</b>, because Stage 02 combines "
         "the files."],
        files=[("tests\\unit\\test_schema.py", read("tests/unit/test_schema.py")),
               ("tests\\unit\\test_business_config.py", read("tests/unit/test_business_config.py")),
               ("tests\\integration\\test_raw_schema.py", read("tests/integration/test_raw_schema.py"))],
        extra=[table(["File", "Type", "Tests"], [
            ["test_schema.py", "Unit", "10"],
            ["test_business_config.py", "Unit", "5"],
            ["test_raw_schema.py", "Integration", "2 functions = 5 runs"],
        ], [60, 40, 60])],
        result=[P("tests\\integration\\.gitkeep removed (the folder now has a real file).")],
    )

    # ---- step 11: run
    story += step(
        11, "Run the tests, the Stage 01 check and the Stage 00 regression check",
        "Run every test, the Stage 01 script, and the Stage 00 script again.",
        ["Tests first, then the script, as in Stage 00.",
         "<b>Regression check:</b> Stage 01 changed config.yaml, so Stage 00 is rerun to "
         "prove the earlier stage still works (it now checks 11 folders)."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\n"
                   "python scripts\\run_stage_01_business_check.py\n"
                   "python scripts\\run_stage_00_environment_check.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + code(log_01, "logs\\stage_01_business_check.log (complete, latest run)")
        + code(regression, "Stage 00 regression check (lines from logs\\stage_00_environment_check.log)"),
    )

    # ---- step 12: README
    story += step(
        12, "Update README.md",
        "Mark Stage 01 Done, add the business documents and the new run command.",
        ["The README must always tell a stranger the current state and how to run everything.",
         "The document links are clickable on GitHub and in VS Code's Markdown preview "
         "(Ctrl+Shift+V)."],
        files=[("README.md (complete, current)", read("README.md"))],
        extra=[table(["Section", "Change"], [
            ["Project Status", "Stage 01: Pending -> Done"],
            ["Business Understanding (new)", "Table of the 6 documents with links, key targets"],
            ["Setup", "Step 7: python scripts\\run_stage_01_business_check.py"],
            ["Documentation", "Stage 01 guide added"],
        ], [55, 110])],
        result=[P("README.md updated.")],
    )

    # ---- step 13: guide
    story += step(
        13, "Build this PDF guide",
        "Move the shared PDF layout into " + mono("src\\nyc_taxi_fare\\utils\\pdf_guide.py")
        + ", shorten the Stage 00 builder to use it, create "
        + mono("scripts\\build_stage_01_guide.py") + " and build both guides.",
        ["Copying ~150 lines of layout code into every builder would mean 11 copies to keep "
         "in sync. Shared code lives in one place (the <b>DRY</b> principle: Don't Repeat "
         "Yourself).",
         "Each builder now contains only its own stage's content.",
         "The Stage 00 guide was rebuilt first, as a regression check of the refactor.",
         "Long code is split into page-sized boxes, so any file length fits."],
        files=[("src\\nyc_taxi_fare\\utils\\pdf_guide.py", read("src/nyc_taxi_fare/utils/pdf_guide.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\build_stage_00_guide.py\n"
                   "python scripts\\build_stage_01_guide.py")],
        result=[P("This document: " + mono("docs\\guides\\" + OUT.name) + ". The Stage 01 "
                  "builder itself is " + mono("scripts\\build_stage_01_guide.py") + ".")],
    )

    # ---- structure
    tree = "\n".join([
        "nyc-taxi-fare-prediction\\",
        T + "configs\\",
        V + L + "config.yaml                        + business section",
        T + "data\\raw\\                             4 CSV files, 6.89 GB",
        T + "docs\\",
        V + T + "business\\                          NEW (Stage 01)",
        V + V + T + "assumptions_and_risks.md",
        V + V + T + "data_requirements.md",
        V + V + T + "kpis_and_metrics.md",
        V + V + T + "problem_statement.md",
        V + V + T + "project_plan.md",
        V + V + L + "stakeholders.md",
        V + L + "guides\\",
        V + "    " + T + "00_NYC_Taxi_Environment_Setup_Guide.pdf",
        V + "    " + L + OUT.name,
        T + "logs\\",
        V + T + "stage_00_environment_check.log",
        V + L + "stage_01_business_check.log",
        T + "scripts\\",
        V + T + "build_stage_00_guide.py",
        V + T + "build_stage_01_guide.py",
        V + T + "run_stage_00_environment_check.py",
        V + L + "run_stage_01_business_check.py",
        T + "src\\nyc_taxi_fare\\",
        V + T + "__init__.py",
        V + T + "config.py",
        V + T + "utils\\",
        V + V + T + "__init__.py",
        V + V + T + "logger.py",
        V + V + L + "pdf_guide.py",
        V + L + "validation\\",
        V + "    " + T + "__init__.py",
        V + "    " + L + "schema.py",
        T + "tests\\",
        V + T + "conftest.py",
        V + T + "integration\\",
        V + V + L + "test_raw_schema.py",
        V + L + "unit\\",
        V + "    " + T + "test_business_config.py",
        V + "    " + T + "test_config.py",
        V + "    " + T + "test_logger.py",
        V + "    " + L + "test_schema.py",
        T + "(app, ds_env, models, notebooks, reports: unchanged)",
        T + ".gitignore",
        T + "environment.yml",
        L + "README.md",
    ])
    story.append(P("Project structure at the end of Stage 01", "h1"))
    story += code(tree)
    story.append(PageBreak())

    # ---- recreate
    story.append(P("Recreate Stage 01 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Steps 1-6 - the six documents (content: Steps 1-6)\n"
        "code docs\\business\\problem_statement.md\n"
        "code docs\\business\\stakeholders.md\n"
        "code docs\\business\\kpis_and_metrics.md\n"
        "code docs\\business\\data_requirements.md\n"
        "code docs\\business\\assumptions_and_risks.md\n"
        "code docs\\business\\project_plan.md\n\n"
        "# Step 7  - add business_docs path + business section to configs\\config.yaml\n\n"
        "# Steps 8-10 - schema.py, runner script, tests (content: Steps 8-10)\n\n"
        "# Step 11 - run everything\n"
        "python -m pytest tests -v\n"
        "python scripts\\run_stage_01_business_check.py\n"
        "python scripts\\run_stage_00_environment_check.py\n\n"
        "# Step 12 - update README.md\n\n"
        "# Step 13 - build the guides\n"
        "python scripts\\build_stage_00_guide.py\n"
        "python scripts\\build_stage_01_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Read the real data before writing requirements",
         "Found RateCodeID vs RatecodeID, which would have broken Stage 02 silently"],
        ["Classify every column (feature / target / cleaning / forbidden)",
         "Makes data leakage visible and testable instead of a matter of memory"],
        ["Set targets before modeling",
         "Prevents moving the goalposts after seeing results"],
        ["Copy document decisions into config",
         "Code uses exactly the agreed rules; one place to change them"],
        ["Rerun earlier stages after changes (regression)",
         "Proves new work did not break finished work"],
        ["Keep shared code in one module (DRY)",
         "One change updates all PDF guides"],
    ], [70, 95])

    story.append(P("Next: Stage 02 - Data Ingestion", "h1"))
    story += bullets([
        "Read the 4 CSV files (6.89 GB) with <b>DuckDB</b>, without loading them fully into memory.",
        "Apply " + mono("column_renames") + " (RateCodeID -> RatecodeID) and set proper data types.",
        "Write compressed <b>Parquet</b> files to " + mono("data\\interim\\") + " (much smaller "
        "and faster to read than CSV).",
        "Count rows per file and check that no rows were lost.",
        "Guide: 02_NYC_Taxi_Data_Ingestion_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 01 - Business Understanding Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
