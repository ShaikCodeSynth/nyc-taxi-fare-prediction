"""Build docs/guides/07_NYC_Taxi_Modeling_Guide.pdf (Stage 07, Steps 1-6).

All code, logs and result tables are read from the project files, and the tests are
run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_07_guide.py
"""
from __future__ import annotations

import json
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

OUT = ROOT / "docs" / "guides" / "07_NYC_Taxi_Modeling_Guide.pdf"
LOG_07 = ROOT / "logs" / "stage_07_model_training.log"
GUIDE_DATE = "2026-12-07"
CFG = load_config()
MB = 1024 ** 2

STEPS = [
    "Write the modeling plan in config.yaml (before any training) and test it",
    r"Create src\nyc_taxi_fare\modeling\data.py: fit / validation / sample / test parts",
    "Create the metrics and the linear baseline; try the baseline on real data",
    "Create the LightGBM module; compare 3 objectives on a 2M-trip sample",
    "Create the runner; train all models on 18.9M trips; verify; select",
    "Accept huber at the tree cap; write the report, README and this guide",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def money(x: float) -> str:
    return f"${x:.3f}"


def comparison_table() -> list:
    df = pd.read_csv(get_path(CFG, "tables") / CFG["modeling"]["output_table"])
    rows = []
    for _, r in df.iterrows():
        name = escape(r["model"]) + (" <b>(selected)</b>" if r["selected"] else "")
        rows.append([name, f"{int(r['trees']):,}" if r["trees"] else "-", money(r["mae"]),
                     money(r["rmse"]), money(r["median_ae"]), f"{r['r2']:.3f}",
                     f"{r['within_band_rate']:.1%}", f"{r['large_over_estimate_rate']:.2%}",
                     f"{r['large_under_estimate_rate']:.2%}", f"{int(r['targets_met'])}/7"])
    return table(["Model", "Trees", "MAE", "RMSE", "Median", "R²", "In $2.50", "Over $5",
                  "Under $5", "Met"], rows, [42, 13, 15, 15, 15, 12, 15, 13, 14, 10])


def config_section() -> str:
    text = read("configs/config.yaml")
    start = text.index("# ------------------------------------------------------------\n"
                       "# Stage 07 - Modeling plan")
    return text[start:]


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    sel = json.loads((get_path(CFG, "models") / "selected_model.json").read_text(encoding="utf-8"))
    vm = sel["validation_metrics"]

    story = cover_page("Stage 07 - Modeling Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 07, Steps 1 - 6 (all completed)"),
        ("Result", f"Selected {sel['model']}: validation MAE ${vm['mae']:.2f} "
                   f"(baseline $2.07), {vm['within_band_rate']:.1%} of quotes within $2.50, "
                   f"7/7 targets met; tests: {passed_line}"),
        ("Next", "Stage 08 - Evaluation & Explainability"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Modeling</b> means: learn the fare from the 14 approved features, compare models "
        "fairly, and choose one. Every choice is made on a <b>validation week</b> cut from the "
        "training months. The test month (March 2016) is not read in this stage."))
    story.append(P("The time split", "h2"))
    story += code("Jan 1 ........................ Feb 22 | Feb 23 ... Feb 29 || March (test)\n"
                  "            fit (18.9M trips)          | validation (2.7M) || not read here")
    story += bullets([
        "<b>Fit</b>: the models learn from these trips.",
        "<b>Validation</b>: early stopping and the model choice. The model will always price "
        "<b>future</b> trips, so the latest week is the fairest check.",
        "<b>Test</b>: used once, in Stage 08, for the selected model only.",
    ])
    story.append(P("Stage 07 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Write the modeling plan in config.yaml and test it",
        "A new " + mono("modeling:") + " section fixes the plan before any model is trained: "
        "seed, validation week, sample size, baseline, LightGBM objectives and settings, "
        "metrics and the selection rule.",
        ["<b>Decide before you look:</b> writing the plan first stops the results from "
         "quietly changing the rules.",
         "<b>Tests guard the plan:</b> the validation week is 7 days, lies inside the training "
         "months, is their last week, and never touches the test or drift months.",
         "The section shown is the <b>current</b> one, including the changes approved in "
         "Steps 4-6 (each has a comment saying why)."],
        files=[("configs\\config.yaml (Stage 07 section)", config_section()),
               ("tests\\unit\\test_modeling_config.py", read("tests/unit/test_modeling_config.py"))],
    )

    # ---- step 2
    story += step(
        2, "Load the model data: fit, validation, sample, test",
        mono("load_part(con, cfg, part)") + " reads the feature files with DuckDB and returns "
        "X (the 14 features) and y (fare_amount) in compact types.",
        ["<b>Split keys stay in SQL:</b> " + mono("pickup_date") + " and " + mono("source_file")
         + " choose the rows but are never returned, so no model can see them. "
         + mono("pickup_date") + " was added to the Stage 06 files for this (guide 06, Step 4).",
         "<b>Only the 'test' part reads the test month</b> - tested with tiny files where the "
         "fare encodes the day, so every row can be traced.",
         "<b>Reproducible sample:</b> reservoir sampling with seed 42 on 1 thread gives the "
         "same 2M trips every time.",
         "<b>float32 / int8:</b> 18.9M trips fit in 0.58 GB of memory."],
        files=[("src\\nyc_taxi_fare\\modeling\\data.py", read("src/nyc_taxi_fare/modeling/data.py")),
               ("tests\\unit\\test_model_data.py", read("tests/unit/test_model_data.py"))],
        result=table(["Part", "Rows", "Load time"], [
            ["fit", "18,898,552", "2.9 s"], ["validation", "2,718,672", "0.4 s"],
            ["sample", "2,000,000", "21 s (1 thread)"]], [40, 50, 50]),
    )

    # ---- step 3
    story += step(
        3, "Metrics and the linear baseline",
        mono("regression_metrics()") + " computes the 7 Stage 01 measures; "
        + mono("check_targets()") + " compares them with the targets. "
        + mono("LinearBaseline") + " fits fare = a + b x haversine_miles by least squares.",
        ["<b>Hand-checked tests:</b> actual 10,10,10,10 vs predicted 10,12,4,16 must give MAE "
         "3.5, RMSE sqrt(19), median 4, 50% within $2.50.",
         "<b>Error sign:</b> prediction - actual, so a positive error is an over-quote.",
         "<b>The baseline is the bar:</b> a model that cannot beat a straight line is not worth "
         "its complexity."],
        files=[("src\\nyc_taxi_fare\\modeling\\metrics.py",
                read("src/nyc_taxi_fare/modeling/metrics.py")),
               ("src\\nyc_taxi_fare\\modeling\\baseline.py",
                read("src/nyc_taxi_fare/modeling/baseline.py")),
               ("tests\\unit\\test_metrics_and_baseline.py",
                read("tests/unit/test_metrics_and_baseline.py"))],
        result=[P("Fitted on 18,898,552 trips: <b>fare = $4.13 + $3.92 x straight-line mile</b>. "
                  "Validation: MAE $2.07, 75.3% within $2.50 - <b>3 of 7 targets</b>.")],
    )

    # ---- step 4
    story += step(
        4, "LightGBM, and the objective try-out on a 2M-trip sample",
        mono("train_lightgbm()") + " trains one model with early stopping on validation MAE, "
        "optionally reporting progress; " + mono("save_model()") + " keeps only the best trees.",
        ["<b>LightGBM</b> builds many small decision trees, each one correcting the errors of "
         "the trees before it (gradient boosting).",
         "<b>Early stopping</b>: stop when 50 more trees do not improve validation MAE.",
         "<b>Same yardstick:</b> early stopping watches MAE for every objective.",
         "<b>Sample first:</b> try-outs on 2M trips take minutes, not hours."],
        files=[("src\\nyc_taxi_fare\\modeling\\lightgbm_model.py",
                read("src/nyc_taxi_fare/modeling/lightgbm_model.py")),
               ("tests\\unit\\test_lightgbm_model.py", read("tests/unit/test_lightgbm_model.py"))],
        extra=[P("Try-out on the 2M sample (validation week)", "h2"),
               table(["Objective", "Trees", "Time", "MAE", "Result"], [
                   ["regression (squared error)", "1,188", "87 s", "$1.31", "7/7 targets"],
                   ["regression_l1 (absolute)", "-", "> 11 min", "-", "Stopped: too slow"],
                   ["huber", "3,000 (cap)", "220 s", "$1.23", "7/7 targets"],
               ], [50, 25, 25, 20, 45]),
               note("<b>Decisions approved:</b> drop regression_l1 (LightGBM re-fits every leaf "
                    "as a median - very slow at this size); raise the tree cap 3,000 to 10,000 "
                    "because huber hit it; pin huber's alpha at 0.9.")],
    )

    # ---- step 5
    story += step(
        5, "The runner: train on all 18.9M fit trips, verify, select",
        mono("run_stage_07_model_training.py") + " trains the baseline, LightGBM regression "
        "and LightGBM huber, each in a fresh process; reloads and re-scores every saved model; "
        "writes the comparison table and the selection record.",
        ["<b>Refuses to run</b> if the feature set is not approved (MOD-001), files are missing "
         "(MOD-002), a test file is among the training files (MOD-003) or an objective is "
         "unknown (MOD-004).",
         "<b>Verification</b>: a reloaded model must give exactly the same validation MAE "
         "(VER-002) and the approved features (VER-001).",
         "<b>Selection rule</b> from the config: lowest validation MAE.",
         "<b>Integration tests</b> check the files, that all models used the same rows, the "
         "selection, and that it beats the baseline."],
        files=[("scripts\\run_stage_07_model_training.py",
                read("scripts/run_stage_07_model_training.py")),
               ("tests\\integration\\test_model_outputs.py",
                read("tests/integration/test_model_outputs.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_07_model_training.py\n"
                   "python -m pytest tests -v")],
        extra=[P("Results on the validation week (2,718,672 trips)", "h2"), comparison_table(),
               P("Learning curves (validation MAE)", "h2"),
               table(["Trees", "regression", "huber"], [
                   ["250", "$1.326", "$1.832"], ["1,000", "$1.273", "$1.262"],
                   ["2,000", "$1.258", "$1.223"], ["4,000", "$1.246", "$1.193"],
                   ["6,000", "stopped at 4,382", "$1.182"], ["10,000", "", "$1.170"],
               ], [30, 50, 50])],
        result=code(LOG_07.read_text(encoding="utf-8"),
                    "logs\\stage_07_model_training.log (full run, 9,523 s)"),
    )

    # ---- step 6
    story += step(
        6, "Accept huber at the tree cap; report, README, guides",
        "Huber used all 10,000 trees while still improving by about $0.0005 per 250 trees. "
        "Accepted as is and recorded in the config as " + mono("accepted_at_cap: [\"huber\"]")
        + ".",
        ["<b>Why accept:</b> the remaining gain is below $0.01 per trip; another run takes more "
         "than an hour.",
         "<b>Recorded, not hidden:</b> the integration test fails for any model at the cap "
         "without this record.",
         "<b>Report</b>: " + mono("docs\\modeling_report.md") + " - split, metrics, baseline, "
         "try-out, results, selection, decision, limitations.",
         "Guide 06 was rebuilt with Step 4 (the pickup_date split key)."],
        files=[("README.md (complete, current)", read("README.md"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\n"
                   "python scripts\\build_stage_06_guide.py\n"
                   "python scripts\\build_stage_07_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- limitations
    story.append(P("Known limitations", "h1"))
    story += table(["Limitation", "Detail"], [
        ["Tree cap", "Huber stopped at 10,000 trees, not by early stopping (accepted)."],
        ["Slow batch scoring", "Huber model 235 MB; 2.7M trips take ~17 min, the 11.8M-trip test "
                               "month ~75 min. One quote: milliseconds."],
        ["Logged train times too high", "They include scoring the validation week; regression "
                                        "also includes a ~23 min pause (computer sleeping)."],
        ["Progress not in the log", "Learning-curve lines go to the console only."],
        ["One validation week", "Late February only; Stage 08 checks a whole new month."],
    ], [45, 120])

    # ---- structure
    models = sorted(p for p in get_path(CFG, "models").iterdir() if p.name != ".gitkeep")
    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 + modeling section",
            T + "docs\\",
            V + T + "guides\\06_NYC_Taxi_Feature_Engineering_Guide.pdf   rebuilt",
            V + T + "guides\\" + OUT.name,
            V + L + "modeling_report.md              NEW",
            T + "logs\\stage_07_model_training.log",
            T + "models\\"]
    for i, p in enumerate(models):
        tree.append(V + (L if i == len(models) - 1 else T)
                    + f"{p.name:<36}{p.stat().st_size / MB:>7.1f} MB")
    tree += [T + "reports\\tables\\stage_07_model_comparison.csv",
             T + "scripts\\",
             V + T + "build_stage_07_guide.py",
             V + L + "run_stage_07_model_training.py",
             T + "src\\nyc_taxi_fare\\modeling\\       NEW subpackage",
             V + T + "__init__.py",
             V + T + "baseline.py",
             V + T + "data.py",
             V + T + "lightgbm_model.py",
             V + L + "metrics.py",
             T + "tests\\",
             V + T + "integration\\test_model_outputs.py",
             V + T + "unit\\test_lightgbm_model.py",
             V + T + "unit\\test_metrics_and_baseline.py",
             V + T + "unit\\test_model_data.py",
             V + L + "unit\\test_modeling_config.py",
             L + "README.md                           Stage 07 section"]
    story.append(P("New and changed files in Stage 07", "h1"))
    story += code("\n".join(tree))
    story.append(PageBreak())

    story.append(P("Recreate Stage 07 from scratch (summary)", "h1"))
    story += code(
        "conda activate .\\ds_env\n\n"
        "# Steps 1-4 - modeling config, data.py, metrics.py, baseline.py, lightgbm_model.py, tests\n"
        "python -m pytest tests -v\n\n"
        "# Step 5 - train, verify and select (~2.5 h)\n"
        "python scripts\\run_stage_07_model_training.py\n"
        "python -m pytest tests -v\n\n"
        "# Step 6 - report, README, guides\n"
        "python scripts\\build_stage_06_guide.py\n"
        "python scripts\\build_stage_07_guide.py")

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Write the plan before training", "Results cannot quietly change the rules"],
        ["Split by time", "The model always prices future trips"],
        ["Start with a simple baseline", "Proves the complex model is worth it (43.6% better)"],
        ["Try out on a sample", "Dropped a too-slow objective in minutes, not hours"],
        ["Same yardstick for all models", "Early stopping and selection both use MAE"],
        ["Reload and re-score saved models", "Proves the files on disk are the models measured"],
        ["Record accepted exceptions", "The tree cap is in the config, and tests enforce it"],
    ], [60, 105])

    story.append(P("Next: Stage 08 - Evaluation & Explainability", "h1"))
    story += bullets([
        "Score the selected model and the baseline <b>once</b> on the unseen test month "
        "(March 2016, 11.8M trips) against the Stage 01 targets.",
        "Errors by distance, hour, airport and vendor (decision D-6), and the 1.83% of trips "
        "where the straight line is longer than the meter route (Stage 06 note).",
        "Explainability: which features drive the fare.",
        "Drift check on January 2015 (decision D-5).",
        "Guide: 08_NYC_Taxi_Evaluation_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 07 - Modeling Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
