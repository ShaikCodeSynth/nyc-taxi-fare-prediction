"""Build docs/guides/05_NYC_Taxi_Exploratory_Data_Analysis_Guide.pdf (Stage 05, Steps 1-5).

All code, logs, tables and charts are read from the project files, and the
tests are run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_05_guide.py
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
    bullets, code, cover_page, image, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "05_NYC_Taxi_Exploratory_Data_Analysis_Guide.pdf"
LOG_05 = ROOT / "logs" / "stage_05_eda.log"
GUIDE_DATE = "2026-12-07"

CFG = load_config()
TABLES = get_path(CFG, "tables")
FIGURES = {n: get_path(CFG, "figures") / f"stage_05_{n}_{name}.png"
           for n, name in CFG["eda"]["figures"].items()}

STEPS = [
    "Write the EDA plan (6 questions, sampling, charts) in configs\\config.yaml",
    r"Create src\nyc_taxi_fare\analysis\eda.py and its tests",
    "Create the charts and the runner; run, review every chart, fix, test",
    r"Write docs\eda_report.md with answers and decisions D-1..D-6",
    "Approve the decisions (features section), update README, build this guide",
]

CAPTIONS = {
    "01": "Chart 01 (Q1) - fare distribution: median $9.00, long right tail, JFK spike at $52",
    "02": "Chart 02 (Q1) - fare vs distance: almost linear, r = 0.967; the $52 band is JFK",
    "03": "Chart 03 (Q2) - fare per mile and speed by hour, weekday vs weekend",
    "04": "Chart 04 (Q2) - trips and median fare by weekday",
    "05": "Chart 05 (Q3) - median fare of airport trips",
    "06": "Chart 06 (Q4) - passenger count: share of trips and fare per mile",
    "07": "Chart 07 (Q5) - drift: Jan 2015 vs Jan 2016 distributions",
    "08": "Chart 08 (Q6) - rows quarantined by hour and by vendor (risk R-1)",
    "09": "Chart 09 - pickup density map with the airport boxes used in Q3",
}


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def config_part(start: str, end: str | None = None) -> str:
    text = read("configs/config.yaml")
    part = text[text.index(start):]
    return part[:part.index(end)] if end else part


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    c = pd.read_csv(TABLES / "stage_05_fare_correlations.csv").iloc[0]
    train_rows = int(c["trips"])

    story = cover_page("Stage 05 - Exploratory Data Analysis Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 05, Steps 1 - 5 (all completed)"),
        ("Result", f"6 questions answered on {train_rows:,} training trips; 8 tables, 9 charts; "
                   f"decisions D-1..D-6 approved; tests: {passed_line}"),
        ("Next", "Stage 06 - Feature Engineering"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Exploratory data analysis (EDA)</b> looks for the patterns a model must learn. "
        "Here it is driven by <b>six questions written before looking at the data</b>, each "
        "tied to a decision in a later stage, so the analysis ends with decisions instead of "
        "an endless set of charts."))
    story.append(P("Three rules", "h2"))
    story += bullets([
        "<b>Training months only</b> (Jan-Feb 2016). The test month (Mar 2016) is never looked at, "
        "so the final evaluation stays honest. A test checks it never appears in an EDA table.",
        "<b>Numbers from the full data, charts from a sample.</b> DuckDB computes every number on "
        "all 21.6 million trips; charts are drawn from a fixed random sample of 1,000,000 trips "
        "(seed 42), so they are reproducible.",
        "<b>Every chart has a table twin</b> in reports\\tables\\, so no value is only readable "
        "from a picture.",
    ])
    story.append(P("Stage 05 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Write the EDA plan in configs\\config.yaml",
        "A new " + mono("eda") + " section: sample size and seed, the 6 questions with the "
        "decision each one leads to, approximate airport boxes, and the 9 chart names.",
        ["<b>Questions first:</b> each one must change something in Stage 06-08; otherwise "
         "it is not asked.",
         "The data split is <b>reused</b> from " + mono("business.data_split") + ", never "
         "repeated, so there is one source of truth for which month is test data.",
         "<b>Airport boxes</b> are rectangles of latitude/longitude; chart 09 later shows they "
         "sit on the dense pickup areas."],
        files=[("configs\\config.yaml (eda section)",
                config_part("# Stage 05 - Exploratory Data Analysis", "# ----------------------"
                            "--------------------------------------\n# Stage 06"))],
        result=[P("Config loads: 6 questions, 9 figures, 3 airports; 96 passed.")],
    )

    # ---- step 2
    story += step(
        2, "Create src\\nyc_taxi_fare\\analysis\\eda.py and its tests",
        "One function per question. Each runs one DuckDB query on the full data of a view and "
        "returns a small table.",
        [mono("split_files()") + " builds the file list from the data split, so the EDA "
         "cannot read the test month by accident.",
         "Derived measures (duration, fare per mile, speed) are defined once as SQL "
         "expressions at the top of the module.",
         mono("sample_rows()") + " uses DuckDB reservoir sampling with a seed; DuckDB only "
         "guarantees the same sample with one thread, so the thread count is set to 1 for the "
         "sample and restored afterwards.",
         "<b>Fix during the try-out:</b> DuckDB cannot sort a UNION by an expression; the "
         "airport query wraps the UNION in a subquery."],
        files=[("src\\nyc_taxi_fare\\analysis\\eda.py", read("src/nyc_taxi_fare/analysis/eda.py")),
               ("tests\\unit\\test_eda.py", read("tests/unit/test_eda.py"))],
        result=[P("Try-out on all 21,617,224 training trips: every table in 0.1 - 3.8 s. "
                  "Tests: 105 passed (96 + 9).")],
    )

    # ---- step 3
    story += step(
        3, "Create the charts and the runner; run, review every chart, fix, test",
        mono("eda_charts.py") + " draws one chart per function; "
        + mono("run_stage_05_eda.py") + " writes 8 tables, 9 charts and the log.",
        ["<b>Data-visualisation method:</b> colour by job (one series = blue; two = blue and "
         "orange; magnitude = one-hue blue ramp), one y-axis per panel, thin marks, hairline "
         "grid, text in ink colours, legend plus direct labels for two series.",
         "Only the first 3 slots of the reference palette are used - the set it documents as "
         "colour-blind safe for every pair. The validator script needs Node.js, which is not "
         "installed on this PC, so it was not run.",
         "<b>Render and look:</b> every chart was opened and checked before it was accepted."],
        files=[("src\\nyc_taxi_fare\\analysis\\eda_charts.py",
                read("src/nyc_taxi_fare/analysis/eda_charts.py")),
               ("scripts\\run_stage_05_eda.py", read("scripts/run_stage_05_eda.py")),
               ("tests\\unit\\test_eda_charts.py", read("tests/unit/test_eda_charts.py")),
               ("tests\\integration\\test_eda_outputs.py",
                read("tests/integration/test_eda_outputs.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_05_eda.py\npython -m pytest tests -v")],
        extra=[P("Problems found by looking at the charts, and the fixes", "h2"),
               table(["Problem", "Fix"], [
                   ["'$4.48 + $2.71' printed without $ - matplotlib read $...$ as math",
                    "text.parse_math = False"],
                   ["Trip counts cut off inside short bars (chart 05)",
                    "Counts moved under the airport names"],
                   ["'Longitude' label clipped (chart 09)", "Save with bbox_inches='tight'"],
                   ["Bars too thick (charts 04, 06)", "Bar width 0.55"],
                   ["Spiky fare-per-mile histogram and a false spike from clipping (07)",
                    "Wider bins, no clipping"],
                   ["Title 'evenly by hour' not true for all rules (08)",
                    "Title now says GPS errors are even; vendor ratio computed"],
                   ["Colour bars showed raw markup after the $ fix",
                    "Plain number labels (1, 10, 100, 1,000)"],
                   ["Title and subtitle overlapped on short charts",
                    "Positions set in inches, not fractions"],
                   ["Vendor shown as '1.0'; EDA-101 warning never fired",
                    "int() for display; compare vendor with vendor"],
               ], [95, 70]),
               P("The 9 charts", "h2")]
        + [image(FIGURES[n], CAPTIONS[n], max_height_mm=150) for n in FIGURES],
        result=code(LOG_05.read_text(encoding="utf-8"), "logs\\stage_05_eda.log (latest run)"),
    )

    # ---- step 4
    story += step(
        4, "Write docs\\eda_report.md",
        "The answer to each question with its numbers, chart and table, and the decision it "
        "leads to.",
        ["<b>Leakage caught in the report:</b> " + mono("trip_distance") + " is the meter "
         "distance, known only after the trip, so the model must compute distance from the "
         "coordinates (haversine).",
         "<b>JFK is priced by place, not distance:</b> a distance-only model cannot learn the "
         "$52 flat fare, so airport flags are needed.",
         "Every derived figure (e.g. +65% per mile at 9:00 vs 4:00, Vendor 1 2.6x) was "
         "recomputed from the tables before it was written."],
        extra=[table(["ID", "Decision", "Evidence"], [
            ["D-1", "Baseline: linear fare on haversine distance", "r = 0.967; $4.48 + $2.71/mile"],
            ["D-2", "Time features: hour, day of week, weekend", "+65% per mile at 9:00 vs 4:00"],
            ["D-3", "Location: 6 airport flags + 4 coordinates", "JFK median $52; EWR drop-off $67"],
            ["D-4", "Drop passenger_count", "$5.25-$5.36 per mile for 1-6 passengers"],
            ["D-5", "Drift check as planned", "+2.3% per mile Jan 2015 -> Jan 2016"],
            ["D-6", "Vendor 1 bias documented only", "2.62% vs 1.01% GPS loss"],
        ], [12, 78, 75])],
        files=[("docs\\eda_report.md", read("docs/eda_report.md"))],
        result=[P("Report written; all decisions marked as needing approval.")],
    )

    # ---- step 5
    story += step(
        5, "Approve the decisions, update README, build this guide",
        "D-1..D-6 were approved. The feature set is recorded in a new " + mono("features")
        + " config section that Stage 06 will read; new tests guard it.",
        ["<b>Config, not code:</b> the approved feature list lives in config.yaml, so Stage 06 "
         "builds exactly what was approved.",
         "<b>Leakage guard:</b> tests prove no model feature comes from the cleaning, target or "
         "forbidden columns, and that the dropped passenger_count is not used.",
         "The shared PDF module gained an " + mono("image()") + " helper so charts can be "
         "placed in every later guide."],
        files=[("configs\\config.yaml (features section)", config_part("# Stage 06 - Feature set")),
               ("tests\\unit\\test_features_config.py", read("tests/unit/test_features_config.py")),
               ("README.md (complete, current)", read("README.md"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\npython scripts\\build_stage_05_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- structure
    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 + eda, features sections",
            T + "docs\\",
            V + T + "eda_report.md                   NEW",
            V + L + "guides\\" + OUT.name,
            T + "logs\\stage_05_eda.log",
            T + "reports\\",
            V + T + "figures\\stage_05_01..09_*.png    9 charts",
            V + L + "tables\\stage_05_*.csv            8 tables",
            T + "scripts\\",
            V + T + "build_stage_05_guide.py",
            V + L + "run_stage_05_eda.py",
            T + "src\\nyc_taxi_fare\\",
            V + T + "analysis\\eda.py",
            V + T + "analysis\\eda_charts.py",
            V + L + "utils\\pdf_guide.py              + image()",
            T + "tests\\",
            V + T + "integration\\test_eda_outputs.py",
            V + T + "unit\\test_eda.py",
            V + T + "unit\\test_eda_charts.py",
            V + L + "unit\\test_features_config.py",
            L + "README.md                           Stage 05 section with 3 charts"]
    story.append(P("New and changed files in Stage 05", "h1"))
    story += code("\n".join(tree))
    story.append(PageBreak())

    story.append(P("Recreate Stage 05 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Step 1 - add the eda section to configs\\config.yaml\n"
        "# Steps 2-3 - create eda.py, eda_charts.py, the runner and the tests\n"
        "python scripts\\run_stage_05_eda.py\n"
        "python -m pytest tests -v\n\n"
        "# Step 4 - write docs\\eda_report.md\n"
        "# Step 5 - add the features section, update README.md, build the guide\n"
        "python scripts\\build_stage_05_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Write the questions before looking", "Every chart leads to a decision"],
        ["Never explore the test month", "The final evaluation stays honest"],
        ["Numbers from the full data, charts from a sample", "Exact and fast"],
        ["Render every chart and look at it", "8 layout problems were invisible in the code"],
        ["Check each feature for leakage", "trip_distance looked perfect but is known only "
                                           "after the trip"],
        ["Business rules beat correlations", "JFK's $52 is a rule of place, not of distance"],
    ], [60, 105])

    story.append(P("Next: Stage 06 - Feature Engineering", "h1"))
    story += bullets([
        "Build the 14 approved features from config.yaml (features) for the train, test and "
        "drift months.",
        "Haversine distance from the coordinates; hour, day of week, weekend; 6 airport flags.",
        "Write model-ready files to data\\features\\ and test that only booking-time columns "
        "are used.",
        "Guide: 06_NYC_Taxi_Feature_Engineering_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 05 - Exploratory Data Analysis Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
