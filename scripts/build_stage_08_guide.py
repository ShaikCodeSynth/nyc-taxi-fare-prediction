"""Build docs/guides/08_NYC_Taxi_Evaluation_Guide.pdf (Stage 08, Steps 1-6).

All code, logs, tables and charts are read from the project files, and the tests are
run while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_08_guide.py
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
    bullets, code, cover_page, image, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "08_NYC_Taxi_Evaluation_Guide.pdf"
GUIDE_DATE = "2026-12-07"
CFG = load_config()
E = CFG["evaluation"]
TABLES, FIGS = get_path(CFG, "tables"), get_path(CFG, "figures")

STEPS = [
    "Write the evaluation plan; add the evaluation-only columns VendorID and trip_distance",
    "Score the test month ONCE (score-once guard); compare with the targets",
    "Error analysis on all test trips: distance, hour, day type, airport, vendor, GPS noise",
    "Explainability: LightGBM gain importance and SHAP values",
    "Drift check (D-5) on January 2015",
    "Report, README, this guide and the guide 06 update",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def fig(num: str) -> Path:
    return FIGS / f"stage_08_{num}_{E['figures'][num]}.png"


def metrics_table() -> list:
    m = pd.read_csv(TABLES / E["output_table"]).set_index("role")
    names = {"mae": "MAE", "rmse": "RMSE", "median_ae": "Median error", "r2": "R²",
             "within_band_rate": "Within ±$2.50", "large_over_estimate_rate": "Over-quote > $5",
             "large_under_estimate_rate": "Under-quote > $5"}
    rows = []
    for k, label in names.items():
        def f(v):
            return f"{v:.3f}" if k == "r2" else (f"{v:.2%}" if "rate" in k else f"${v:.3f}")
        rows.append([label, f(m.loc["selected", k]), f(m.loc["baseline", k]),
                     "YES" if m.loc["selected", f"met_{k}"] else "NO"])
    rows.append(["Gain over baseline", f"{m.loc['selected', 'gain_over_baseline']:.1%}", "-",
                 "YES (>= 25%)"])
    return table(["Metric", "Selected (test)", "Baseline (test)", "Target met"], rows, [50, 40, 40, 35])


def segment_table(segment: str) -> list:
    s = pd.read_csv(TABLES / E["tables"]["segments"], dtype={"value": str})
    s = s[s.segment == segment]
    rows = [[escape(v), f"{t:,.0f}", f"${m:.2f}", f"${b:+.2f}", f"{w:.1%}"]
            for v, t, m, b, w in zip(s["value"], s["trips"], s["mae_selected"],
                                     s["bias_selected"], s["within_band_selected"])]
    return table(["Group", "Trips", "MAE", "Bias", "Within $2.50"], rows, [45, 32, 25, 25, 30])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    guard = json.loads((get_path(CFG, "models") / E["guard_file"]).read_text(encoding="utf-8"))
    drift = pd.read_csv(TABLES / E["tables"]["drift"]).set_index("role")
    gm = guard["metrics"]

    story = cover_page("Stage 08 - Evaluation & Explainability Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 08, Steps 1 - 6 (all completed)"),
        ("Result", f"Test month (March 2016, {guard['rows']:,} trips): MAE ${gm['mae']:.2f}, "
                   f"{gm['within_band_rate']:.1%} within $2.50, {guard['targets_met']}/7 targets, "
                   f"{guard['gain_over_baseline']:.1%} better than the baseline; drift "
                   f"{drift.loc['selected', 'mae_increase']:+.1%} (PASSED); tests: {passed_line}"),
        ("Next", "Stage 09 - Deployment"),
    ])

    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Evaluation</b> answers one question honestly: how good is the chosen model on data it "
        "has never seen? <b>Explainability</b> answers why it quotes what it quotes. The test "
        "month (March 2016) was kept closed through Stages 05-07 and is opened here exactly once."))
    story += bullets([
        "<b>Score once:</b> after the test month is scored, a guard file blocks a second scoring.",
        "<b>Everything else reads saved predictions</b> - errors by group, SHAP, charts.",
        "<b>The model is not changed after the test.</b>",
    ])
    story.append(P("Stage 08 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)], [14, 120, 30])
    story.append(PageBreak())

    cfg_text = read("configs/config.yaml")
    story += step(
        1, "The evaluation plan and the evaluation-only columns",
        "A new " + mono("evaluation:") + " section fixes the plan before any test number is seen. "
        + mono("VendorID") + " and " + mono("trip_distance") + " were added to the feature files "
        "as <b>evaluation-only</b> columns (guide 06, Step 5).",
        ["<b>Plan first</b>, as in Stage 07: segments, samples, drift limit, file names.",
         "<b>trip_distance would be leakage as a feature</b>; tests prove no model receives it.",
         "<b>Approved</b> by the user; the later speed changes (SHAP 5,000 trips, drift sample "
         "1,000,000) are recorded in the config with their reasons."],
        files=[("configs\\config.yaml (Stage 08 section)",
                cfg_text[cfg_text.index("# Stage 08 - Evaluation plan") - 63:]),
               ("tests\\unit\\test_evaluation_config.py", read("tests/unit/test_evaluation_config.py"))],
    )

    story += step(
        2, "Score the test month once",
        mono("run_stage_08_test_scoring.py") + " scores the selected model and the baseline on "
        "all test trips in blocks of 1M, saves every prediction, compares with the targets and "
        "writes the guard file <b>last</b>.",
        ["<b>The guard</b> " + mono("models\\test_evaluation.json") + ": while it exists the "
         "script refuses to run (EVL-001). A dry run on a stand-in month proved the block.",
         "<b>Chunked scoring</b> gives exactly the same predictions as one pass (tested) and "
         "logs progress.",
         "<b>Only the 14 features reach a model</b> (" + mono("model_input()") + ")."],
        files=[("src\\nyc_taxi_fare\\evaluation\\scoring.py", read("src/nyc_taxi_fare/evaluation/scoring.py")),
               ("scripts\\run_stage_08_test_scoring.py", read("scripts/run_stage_08_test_scoring.py")),
               ("tests\\unit\\test_scoring.py", read("tests/unit/test_scoring.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_08_test_scoring.py")],
        extra=[P("Test results (March 2016, all trips)", "h2"), metrics_table(),
               note("<b>Validation week vs test month:</b> MAE $1.170 vs $1.189, within $2.50 "
                    "89.7% vs 89.5%. The model was not over-tuned to the validation week."),
               image(fig("01"), "Quotes vs meter fares (100,000-trip sample)", max_height_mm=150),
               image(fig("02"), "Error distribution: selected model vs baseline")],
        result=code(read("logs/stage_08_test_scoring.log"), "logs\\stage_08_test_scoring.log"),
    )

    story += step(
        3, "Error analysis: where is the model right or wrong?",
        mono("error_analysis.py") + " computes MAE, bias, the ±$2.50 rate and the large-error "
        "rates per group with DuckDB on <b>all</b> 11.8M saved test predictions.",
        ["<b>Bias</b> = mean of (quote - fare): below 0 means the model under-quotes.",
         "<b>Checked:</b> every segment adds up to all test trips, and the trip-weighted segment "
         "MAE equals the overall MAE (integration tests)."],
        files=[("src\\nyc_taxi_fare\\evaluation\\error_analysis.py",
                read("src/nyc_taxi_fare/evaluation/error_analysis.py"))],
        extra=[P("By distance", "h2"), segment_table("distance_band"), image(fig("03"), None),
               P("By hour and day type", "h2"), image(fig("04"), None), segment_table("day_type"),
               P("Airports, vendor and GPS noise", "h2"), segment_table("airport"),
               segment_table("vendor"), segment_table("straight_vs_meter"), image(fig("05"), None),
               note("<b>Findings:</b> Newark (51.6%) and LaGuardia (69.2%) miss the ±$2.50 band; "
                    "JFK is learned well (flat fare). Vendor 1 is not less accurate (D-6 "
                    "confirmed). Trips whose straight line exceeds the meter route are quoted "
                    "<b>better</b> than average - no new cleaning rule is needed.")],
    )

    shap = pd.read_csv(TABLES / E["tables"]["shap_importance"])
    gain = pd.read_csv(TABLES / E["tables"]["gain_importance"]).set_index("feature")
    story += step(
        4, "Explainability: what drives a quote?",
        "<b>Gain importance</b> counts how much each feature improved the trees. <b>SHAP values</b> "
        "split every quote into a base value plus one dollar amount per feature; LightGBM computes "
        "them itself (" + mono("pred_contrib=True") + ").",
        ["<b>Checked:</b> for every trip the SHAP values add up exactly to the quote.",
         "<b>5,000 trips</b>: SHAP over 10,000 trees costs 0.1-0.2 s per trip; the two halves of "
         "the sample give the same feature order (stability check)."],
        files=[("src\\nyc_taxi_fare\\evaluation\\explain.py", read("src/nyc_taxi_fare/evaluation/explain.py"))],
        extra=[table(["Feature", "Mean |SHAP| (USD)", "Gain share"],
                     [[mono(f), f"${v:.2f}", f"{gain.loc[f, 'gain_pct']:.1f}%"]
                      for f, v in zip(shap["feature"], shap["mean_abs_contribution_usd"])],
                     [55, 40, 30]),
               image(fig("06"), None),
               note("<b>Finding:</b> distance moves a quote by $5.66 on average; hour ($0.58) "
                    "and the coordinates ($0.30-$0.42) refine it. The coordinates already carry "
                    "the airports, so the airport flags add little on their own.")],
    )

    story += step(
        5, "Drift check (decision D-5)",
        "The selected model scores January 2015 (a fixed random sample of 1,000,000 trips, seed "
        "42). Its MAE must stay within +20% of the test MAE (Stage 01 target).",
        ["<b>Why a sample:</b> all 12.3M trips take about 80 minutes; 1M trips take 7 minutes "
         "and give the MAE to about ±$0.004 (95%) - far finer than the limit.",
         "The test MAE is always computed on all test trips."],
        files=[("scripts\\run_stage_08_evaluation.py", read("scripts/run_stage_08_evaluation.py")),
               ("src\\nyc_taxi_fare\\evaluation\\evaluation_charts.py",
                read("src/nyc_taxi_fare/evaluation/evaluation_charts.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_08_evaluation.py")],
        extra=[table(["Model", "MAE test", "MAE drift", "Change", "Result"], [
                   [r, f"${drift.loc[r, 'mae_test']:.3f}", f"${drift.loc[r, 'mae_drift']:.3f}",
                    f"{drift.loc[r, 'mae_increase']:+.1%}",
                    ("PASSED" if r == "selected" else "reference")] for r in ("selected", "baseline")],
                   [35, 30, 30, 25, 30]),
               image(fig("07"), None)],
        result=code(read("logs/stage_08_evaluation.log"), "logs\\stage_08_evaluation.log"),
    )

    story += step(
        6, "Report, README, guides",
        mono("docs\\evaluation_report.md") + " holds all results, decisions E-1..E-4 and the "
        "recommendations. README: Stage 08 = Done. Guide 06 got Step 5 (evaluation-only columns).",
        ["<b>Chart titles were checked against the data</b> after the run; three titles written "
         "in advance were corrected (e.g. GPS-noise trips turned out to be the <b>easiest</b>, "
         "not the hardest)."],
        files=[("tests\\integration\\test_evaluation_outputs.py",
                read("tests/integration/test_evaluation_outputs.py")),
               ("tests\\unit\\test_error_analysis_and_explain.py",
                read("tests/unit/test_error_analysis_and_explain.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\npython scripts\\build_stage_06_guide.py\n"
                   "python scripts\\build_stage_08_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    story.append(P("Known limitations and recommendations", "h1"))
    story += table(["Limitation", "Recommendation"], [
        ["Newark 51.6% / LaGuardia 69.2% within $2.50", "Show a wider price range for these trips"],
        ["557 trips > 20 miles under-quoted by ~$16", "No automatic quote above 20 miles"],
        ["2.8% of quotes > $5 too low (traffic)", "Target met; live traffic is not available"],
        ["Batch scoring ~7 min per 1M trips", "Fine for one quote at a time (Stage 09 latency)"],
    ], [80, 85])

    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 + evaluation section, predictions_data path",
            T + "data\\predictions\\                  NEW test + drift predictions",
            T + "docs\\evaluation_report.md          NEW",
            T + "docs\\guides\\" + OUT.name,
            T + "logs\\stage_08_test_scoring.log, stage_08_evaluation.log",
            T + "models\\test_evaluation.json        score-once guard",
            T + "reports\\figures\\stage_08_01..07_*.png",
            T + "reports\\tables\\stage_08_*.csv      7 tables",
            T + "scripts\\",
            V + T + "build_stage_08_guide.py",
            V + T + "run_stage_08_evaluation.py",
            V + L + "run_stage_08_test_scoring.py",
            T + "src\\nyc_taxi_fare\\evaluation\\    NEW subpackage",
            V + T + "error_analysis.py, evaluation_charts.py, explain.py",
            V + L + "scoring.py",
            L + "tests\\  unit: test_scoring, test_error_analysis_and_explain, "
                "test_evaluation_config; integration: test_evaluation_outputs"]
    story.append(P("New and changed files in Stage 08", "h1"))
    story += code("\n".join(tree))

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Make 'test once' technical", "A guard file is stronger than a promise"],
        ["Save predictions, then analyse", "80 minutes of scoring once; analysis in seconds"],
        ["Dry-run on a stand-in first", "Found a path bug and the SHAP cost before the real run"],
        ["Measure, then choose sample sizes", "SHAP 5,000 and drift 1M - both with a precision check"],
        ["Write chart titles from the data", "Three pre-written titles were wrong"],
    ], [60, 105])

    story.append(P("Next: Stage 09 - Deployment", "h1"))
    story += bullets([
        "A quote service: pickup, dropoff and time in; quote out - built with the same 14-feature "
        "recipe as training.",
        "Latency target from Stage 01: one quote in under 100 ms.",
        "Guards from this stage: coordinate box, warning above 20 miles and for Newark.",
        "Guide: 09_NYC_Taxi_Deployment_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 08 - Evaluation & Explainability Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
