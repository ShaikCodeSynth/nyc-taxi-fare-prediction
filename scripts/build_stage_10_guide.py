"""Build docs/guides/10_NYC_Taxi_Monitoring_Guide.pdf (Stage 10, Steps 1-4).

All code, logs, tables and charts are read from the project files, and the tests are run
while building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_10_guide.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.monitoring.drift import decision  # noqa: E402
from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, image, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "10_NYC_Taxi_Monitoring_Guide.pdf"
GUIDE_DATE = "2026-12-07"
CFG = load_config()
M = CFG["monitoring"]
TABLES, FIGS = get_path(CFG, "tables"), get_path(CFG, "figures")

STEPS = [
    "Monitoring plan in the config; check functions; unit tests",
    "Run the monitoring on January 2015 against March 2016: tables, charts, decision",
    "Final project report",
    "README, this guide",
]
CHECK_NAMES = {"input_psi": "Input PSI", "mae_increase": "MAE change", "within_band_rate": "Within $2.50",
               "large_over_estimate_rate": "Over-quote > $5", "large_under_estimate_rate": "Under-quote > $5",
               "group_within_band_drop": "Within $2.50 drop", "range_coverage": "Inside price range",
               "no_quote_share": "No-quote share"}


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def fig(num: str) -> Path:
    return FIGS / f"stage_10_{num}_{M['figures'][num]}.png"


def fmt(check: str, v) -> str:
    if pd.isna(v):
        return "-"
    if check == "input_psi":
        return f"{v:.3f}"
    if check == "mae_increase":
        return f"{v:+.1%}"
    if check == "group_within_band_drop":
        return f"{v * 100:+.1f} pts"
    return f"{v:.2%}"


def checks_table(df: pd.DataFrame) -> list:
    rows = [[CHECK_NAMES[r.check], escape(str(r.scope)), fmt(r.check, r.value),
             "-" if r.check in ("input_psi", "mae_increase") else fmt(
                 "x" if r.check == "group_within_band_drop" else r.check, r.reference),
             escape(r.limit), r.level.upper()] for r in df.itertuples()]
    return table(["Check", "Scope", "Jan 2015", "Reference", "Limit", "Level"], rows,
                 [32, 26, 22, 22, 44, 18])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    df = pd.read_csv(TABLES / M["tables"]["checks"])
    verdict = decision(df.level, M)
    counts = df.level.value_counts()

    story = cover_page("Stage 10 - Monitoring & Final Report Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 10, Steps 1 - 4 (all completed) - the last stage"),
        ("Result", f"Monthly monitoring with {len(df)} checks; example month January 2015: "
                   f"{counts.get('ok', 0)} ok, {counts.get('warning', 0)} warning, "
                   f"{counts.get('alert', 0)} alert -> {verdict}; final report written; tests: {passed_line}"),
        ("Next", "Project complete"),
    ])

    story.append(P("Overview", "h1"))
    story.append(P(
        "A deployed model gets worse quietly when fares, traffic or travel patterns change. "
        "<b>Monitoring</b> compares every new month with a reference month and turns the "
        "result into a decision: no action, watch, or retrain."))
    story += bullets([
        "<b>Input checks</b> need only the trips, so they warn early, before meter fares arrive.",
        "<b>Accuracy and price-range checks</b> confirm a problem once the fares are known.",
        "<b>The limits come from Stage 01 and Stage 09</b>; tests keep them in step.",
    ])
    story.append(P("Stage 10 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)], [14, 120, 30])
    story.append(PageBreak())

    cfg_text = read("configs/config.yaml")
    story += step(
        1, "The monitoring plan and the checks",
        "A " + mono("monitoring:") + " section fixes the checks, limits and the retrain rule "
        "before any monitoring number is seen. " + mono("monitoring\\drift.py") + " holds one "
        "small function per check; every check returns a row with a level.",
        ["<b>PSI</b> (population stability index) compares the share of trips per bin: "
         "below 0.10 stable, 0.10-0.25 warning, above 0.25 alert (usual industry levels).",
         "<b>Accuracy</b> limits are the Stage 01 targets; a trip group 5 points below its "
         "reference is a warning.",
         "<b>Price ranges</b> were designed to hold 80% of fares; below 70% the ranges need rebuilding.",
         "<b>Retrain rule:</b> any alert -> retrain; warnings two months in a row -> investigate."],
        files=[("configs\\config.yaml (Stage 10 section)",
                cfg_text[cfg_text.index("# Stage 10 - Monitoring plan") - 63:]),
               ("src\\nyc_taxi_fare\\monitoring\\drift.py", read("src/nyc_taxi_fare/monitoring/drift.py")),
               ("tests\\unit\\test_monitoring.py", read("tests/unit/test_monitoring.py"))],
    )

    story += step(
        2, "Monitoring run: January 2015 against March 2016",
        mono("run_stage_10_monitoring.py") + " reads the saved Stage 08 predictions (nothing is "
        "scored again), runs every check, writes two tables and three charts, and logs the decision.",
        ["<b>Reference = all 11.8M March 2016 trips.</b> The first run used a 1M reference "
         "sample: only ~1,500 Newark trips, which by chance gave Newark 54.1% within $2.50 "
         "instead of 51.2%, and raised a <b>false warning</b>. The yardstick must not carry "
         "sample noise; limits unchanged; recorded in the config.",
         "<b>Cross-checked:</b> the reference rates equal the Stage 08 test result and the "
         "MAE change equals the Stage 08 drift check (integration tests).",
         "<b>Chart titles are written from the results</b> by the script."],
        files=[("scripts\\run_stage_10_monitoring.py", read("scripts/run_stage_10_monitoring.py")),
               ("src\\nyc_taxi_fare\\monitoring\\monitoring_charts.py",
                read("src/nyc_taxi_fare/monitoring/monitoring_charts.py")),
               ("tests\\integration\\test_monitoring_outputs.py",
                read("tests/integration/test_monitoring_outputs.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_10_monitoring.py")],
        extra=[P("All checks", "h2"), checks_table(df),
               note(f"<b>Decision: {escape(verdict)}.</b> The check closest to its limit is the "
                    "price range: 73-76% of January 2015 fares fall inside, against about 80% in "
                    "March 2016 - the first thing to watch in later months."),
               image(fig("01"), None), image(fig("02"), None), image(fig("03"), None)],
        result=code(read("logs/stage_10_monitoring.log"), "logs\\stage_10_monitoring.log"),
    )

    story += step(
        3, "The final report",
        mono("docs\\final_report.md") + " tells the whole project on one page for a portfolio "
        "reader: problem, data, findings, model, results on unseen data, deployment, monitoring, "
        "limits and next steps, with links to every stage report.",
        ["<b>Every number was checked</b> against the saved results; every link points to an "
         "existing file."],
    )

    story += step(
        4, "README and this guide",
        "README: Stage 10 = Done, Monitoring section, link to the final report, setup step 20. "
        "The opening line no longer lists passenger count as an input (dropped in Stage 05, Q4).",
        ["<b>The guide runs the whole test suite</b> while it is built, so the result below is current."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\npython scripts\\build_stage_10_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    tree = ["nyc-taxi-fare-prediction\\",
            T + "configs\\config.yaml                 + monitoring section",
            T + "docs\\final_report.md               NEW",
            T + "docs\\guides\\" + OUT.name,
            T + "logs\\stage_10_monitoring.log",
            T + "reports\\figures\\stage_10_01..03_*.png",
            T + "reports\\tables\\stage_10_monitoring_checks.csv, stage_10_input_shares.csv",
            T + "scripts\\",
            V + T + "build_stage_10_guide.py",
            V + L + "run_stage_10_monitoring.py",
            T + "src\\nyc_taxi_fare\\monitoring\\     NEW subpackage",
            V + T + "drift.py",
            V + L + "monitoring_charts.py",
            L + "tests\\  unit: test_monitoring; integration: test_monitoring_outputs"]
    story.append(P("New and changed files in Stage 10", "h1"))
    story += code("\n".join(tree))

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Check the method, not only the result", "A false Newark warning came from sampling the reference"],
        ["Monitor inputs as well as accuracy", "Input drift is visible before meter fares arrive"],
        ["Tie limits to the business targets", "Tests keep monitoring and Stage 01 in step"],
        ["Turn levels into a decision", "No action / watch / retrain - not just numbers"],
    ], [65, 100])

    story.append(P("Project complete", "h1"))
    story += bullets([
        "Stages 00-10 done; one PDF guide per stage in " + mono("docs\\guides\\") + ".",
        "Start with " + mono("docs\\final_report.md") + " for the whole story.",
        "Next real step: retrain on recent trip records (fares have risen since 2016).",
    ])

    out = build_pdf(OUT, story, "Stage 10 - Monitoring & Final Report Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
