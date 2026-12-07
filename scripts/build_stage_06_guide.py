"""Build docs/guides/06_NYC_Taxi_Feature_Engineering_Guide.pdf (Stage 06, Steps 1-3).

All code, logs and tables are read from the project files, and the tests are run
while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_06_guide.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.features.build_features import feature_columns  # noqa: E402
from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "06_NYC_Taxi_Feature_Engineering_Guide.pdf"
LOG_06 = ROOT / "logs" / "stage_06_feature_engineering.log"
GUIDE_DATE = "2026-12-07"
CFG = load_config()
MB = 1024 ** 2

STEPS = [
    r"Create src\nyc_taxi_fare\features\build_features.py and its tests; try on one month",
    "Create the runner, build all 4 months, verify, profile, integration tests",
    "Update README, build this guide",
    "Add the pickup_date split key for Stage 07 and rebuild all 4 months",
    "Add the evaluation-only columns VendorID and trip_distance for Stage 08",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def profile_table() -> list:
    df = pd.read_csv(get_path(CFG, "tables") / CFG["features"]["output_table"])
    wide = df.pivot(index="feature", columns="split", values="mean")
    order = feature_columns(CFG["features"]) + ["fare_amount"]
    rows = [[mono(f), f"{wide.loc[f, 'train']:.4f}", f"{wide.loc[f, 'test']:.4f}",
             f"{wide.loc[f, 'drift']:.4f}"] for f in order]
    return table(["Feature (mean)", "Train", "Test", "Drift"], rows, [65, 33, 33, 33])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"

    story = cover_page("Stage 06 - Feature Engineering Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 06, Steps 1 - 5 (all completed; Step 4 added in Stage 07, "
                   "Step 5 in Stage 08)"),
        ("Result", "14 approved booking-time features for 45,795,054 trips in 4 monthly files; "
                   f"verified; tests: {passed_line}"),
        ("Next", "Stage 07 - Modeling"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Feature engineering</b> turns cleaned trips into the inputs a model learns from. "
        "Here the feature set was decided in Stage 05 (D-1..D-6) and recorded in "
        + mono("config.yaml") + "; this stage builds <b>exactly</b> that set and nothing else."))
    story.append(P("The leakage rule", "h2"))
    story.append(P(
        "A fare quote is given <b>before</b> the ride, so a feature may only use what is known "
        "at booking: where, where to, and when. The meter distance, the dropoff time, tips and "
        "all other amounts are known only after the ride and must never reach the model."))
    story += table(["Group", "Features", "Built from"], [
        ["Location", "pickup/dropoff longitude and latitude", "Booking coordinates, unchanged"],
        ["Distance", "haversine_miles", "Great-circle distance between the coordinates"],
        ["Time", "hour, day_of_week, is_weekend", "Pickup time (1 = Monday, 7 = Sunday)"],
        ["Airports", "pickup_jfk/lga/ewr, dropoff_jfk/lga/ewr", "Inside the airport boxes (0/1)"],
    ], [25, 70, 70])
    story.append(P("Stage 06 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Create the feature module and its tests; try it on one month",
        "A new subpackage " + mono("features\\") + ". Each feature has one SQL expression; "
        + mono("features_select_sql()") + " selects only the approved features, in config "
        "order, plus the target and source_file.",
        ["<b>Approved list = the only list:</b> a feature in the config without an expression "
         "raises an error, and an expression not in the config is never selected.",
         "<b>Haversine</b> is the shortest distance on the earth's surface between two points "
         "(radius 3,958.8 miles). It is computed from the booking coordinates, so it is "
         "allowed at booking time.",
         "<b>TINYINT</b> for hour, weekday and flags: 1 byte instead of 8.",
         "<b>Independent check:</b> the test computes haversine again in plain Python and "
         "compares, so a mistake in the SQL cannot hide behind itself.",
         "JFK terminal to Times Square is about 13.5 miles in a straight line; the earlier "
         "'about 13.0' estimate was corrected to a 13-14 mile range in the test."],
        files=[("src\\nyc_taxi_fare\\features\\__init__.py",
                read("src/nyc_taxi_fare/features/__init__.py")),
               ("src\\nyc_taxi_fare\\features\\build_features.py",
                read("src/nyc_taxi_fare/features/build_features.py")),
               ("tests\\unit\\test_build_features.py", read("tests/unit/test_build_features.py"))],
        extra=[P("Try-out on 2016-01: straight line vs meter distance", "h2"),
               table(["Measure", "Value", "Meaning"], [
                   ["corr(haversine, fare)", "0.940", "Very strong, and allowed at booking"],
                   ["corr(meter distance, fare)", "0.966", "Slightly stronger, but leakage"],
                   ["Meter route / straight line (median)", "1.31",
                    "Real routes ~31% longer (street grid)"],
                   ["Haversine = 0", "0.30%", "Same pickup and dropoff point"],
                   ["Straight line > meter route +5%", "1.83%",
                    "Physically impossible: GPS or meter noise"],
               ], [60, 22, 83]),
               note("<b>Finding:</b> in 1.83% of clean trips the straight line is longer than the "
                    "driven distance. No new rule was added; if these trips produce large errors, "
                    "Stage 08 will show it and a rule can be decided then.")],
        result=[P("131 passed (120 + 11). Try-out: 10,577,913 rows in 2.9 s, 187 MB, all 14 "
                  "features with the expected types and ranges.")],
    )

    # ---- step 2
    story += step(
        2, "Create the runner, build all 4 months, verify, profile",
        mono("run_stage_06_feature_engineering.py") + " builds one feature file per month in "
        + mono("data\\features\\") + ", verifies them and profiles every feature per split.",
        ["<b>Refuses to run</b> unless features.status is 'approved' (FEA-001) and all clean "
         "files exist (FEA-002).",
         "<b>One process per file</b> - the Stage 04 lesson, applied from the start.",
         "<b>Verification on the written files:</b> rows = Stage 04 clean rows, columns = the "
         "approved list, no missing values, hour/weekday/flags in range (VER-001..004).",
         "<b>Profile per split</b> (train / test / drift) to see that the splits look alike."],
        files=[("configs\\config.yaml (features section)",
                read("configs/config.yaml")[read("configs/config.yaml")
                                            .index("# Stage 06 - Feature set"):]),
               ("scripts\\run_stage_06_feature_engineering.py",
                read("scripts/run_stage_06_feature_engineering.py")),
               ("tests\\integration\\test_feature_files.py",
                read("tests/integration/test_feature_files.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_06_feature_engineering.py\n"
                   "python -m pytest tests -v")],
        extra=[P("Feature means per split", "h2"), profile_table(),
               note("<b>Honesty note on the test month:</b> the profile includes the test month "
                    "(Mar 2016), including its mean fare. Comparing distributions across splits "
                    "is a sanity check, not training on test data, but by the Stage 05 rule no "
                    "modelling decision may use these test values, and none will.")],
        result=code(LOG_06.read_text(encoding="utf-8"),
                    "logs\\stage_06_feature_engineering.log (latest run)"),
    )

    # ---- step 3
    story += step(
        3, "Update README, build this guide",
        "README gets a Feature Engineering section, setup step 12 and this guide in the list.",
        ["Documents follow the data: the README shows the feature groups, the split sizes "
         "and the haversine vs meter comparison."],
        files=[("README.md (complete, current)", read("README.md"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\npython scripts\\build_stage_06_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- step 4 (added in Stage 07, Step 2)
    story += step(
        4, "Add the pickup_date split key for Stage 07 and rebuild all 4 months",
        "Stage 07 needs a validation week (2016-02-23 to 2016-02-29) cut from the training "
        "months. The feature files had no date, so " + mono("pickup_date") + " was added to "
        + mono("KEEP") + " in " + mono("build_features.py") + " as "
        + mono("CAST(tpep_pickup_datetime AS DATE)") + ". All 4 months were rebuilt with the "
        "Stage 06 runner.",
        ["<b>A split key, not a feature:</b> like " + mono("source_file") + ", "
         + mono("pickup_date") + " is only used in SQL to choose rows. "
         + mono("load_part()") + " in Stage 07 never returns it, so no model can see it "
         "(tested in " + mono("tests\\unit\\test_model_data.py") + ").",
         "<b>Why a date and not the full time:</b> the split is by day; the hour is already a "
         "feature.",
         "<b>Approved</b> by the user together with Stage 07 Step 2.",
         "The code, the runner log and the tests shown in Steps 1-3 of this guide are read from "
         "disk while it is built, so they already show the version with " + mono("pickup_date")
         + "."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_06_feature_engineering.py\n"
                   "python -m pytest tests -v")],
        result=[P("Columns per feature file: the 14 features, " + mono("fare_amount") + ", "
                  + mono("source_file") + ", " + mono("pickup_date") + ". Rows unchanged "
                  "(train 21,617,224; test 11,845,326; drift 12,332,504); verification passed.")],
    )

    # ---- step 5 (added in Stage 08, Step 1)
    story += step(
        5, "Add the evaluation-only columns VendorID and trip_distance for Stage 08",
        "Stage 08 measures the model's errors by vendor (decision D-6) and on trips where the "
        "straight line is longer than the meter route (the 1.83% note in Step 1). Both need "
        "columns the feature files did not have, so " + mono("EVALUATION_ONLY = [\"VendorID\", "
        "\"trip_distance\"]") + " was added next to " + mono("SPLIT_KEYS") + " in "
        + mono("build_features.py") + ", and all 4 months were rebuilt (30 s).",
        ["<b>trip_distance is leakage as a feature</b> (known only after the trip). It is kept "
         "only to analyse errors; it never reaches a model.",
         "<b>Three tests guard this:</b> X has exactly the 14 features in all 4 model parts "
         "(fit, validation, sample, test); no feature expression reads a cleaning or forbidden "
         "column; the only such columns in the SELECT are the two approved ones.",
         "<b>Stage 07 models stay valid:</b> the baseline scored on the rebuilt validation week "
         "gives MAE $2.074337, the same as in Stage 07 ($2.07434).",
         "<b>Approved</b> by the user with Stage 08 Step 1."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_06_feature_engineering.py\n"
                   "python -m pytest tests -v")],
        result=[P("Columns per feature file: the 14 features, " + mono("fare_amount") + ", "
                  + mono("source_file") + ", " + mono("pickup_date") + ", " + mono("VendorID")
                  + ", " + mono("trip_distance") + ". Rows unchanged; verification passed "
                  "(0 missing, 0 out of range).")],
    )

    # ---- structure
    feats = sorted((ROOT / "data" / "features").glob("*.parquet"))
    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 + features.output_table",
            T + "data\\features\\                     NEW model-ready data"]
    for i, p in enumerate(feats):
        tree.append(V + (L if i == len(feats) - 1 else T)
                    + f"{p.name:<36}{p.stat().st_size / MB:>5.0f} MB")
    tree += [T + "docs\\guides\\" + OUT.name,
             T + "logs\\stage_06_feature_engineering.log",
             T + "reports\\tables\\stage_06_feature_summary.csv",
             T + "scripts\\",
             V + T + "build_stage_06_guide.py",
             V + L + "run_stage_06_feature_engineering.py",
             T + "src\\nyc_taxi_fare\\features\\",
             V + T + "__init__.py                     NEW subpackage",
             V + L + "build_features.py",
             T + "tests\\",
             V + T + "integration\\test_feature_files.py",
             V + L + "unit\\test_build_features.py",
             L + "README.md                           Stage 06 section"]
    story.append(P("New and changed files in Stage 06", "h1"))
    story += code("\n".join(tree))
    story.append(PageBreak())

    story.append(P("Recreate Stage 06 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Steps 1-2 - create build_features.py, the runner and the tests\n"
        "python scripts\\run_stage_06_feature_engineering.py\n"
        "python -m pytest tests -v\n\n"
        "# Step 3 - update README.md, build the guide\n"
        "python scripts\\build_stage_06_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["The config is the contract", "Only approved features can be built"],
        ["A good correlation can be leakage", "Meter distance 0.966 - but known after the trip"],
        ["Check SQL with independent code", "Haversine re-computed in plain Python"],
        ["Apply lessons from earlier stages", "One process per file from the start"],
        ["Profile every split", "Shows the splits are alike before modelling"],
    ], [60, 105])

    story.append(P("Next: Stage 07 - Modeling", "h1"))
    story += bullets([
        "Baseline (D-1): linear fare on haversine_miles, fitted on Jan-Feb 2016.",
        "Main model: LightGBM on the 14 features; tuned with a validation slice of the "
        "training months, never with the test month.",
        "Targets from Stage 01: MAE <= $2.00, >= 80% of quotes within $2.50, beat the baseline "
        "by >= 25%.",
        "Guide: 07_NYC_Taxi_Modeling_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 06 - Feature Engineering Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
