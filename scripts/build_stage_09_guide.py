"""Build docs/guides/09_NYC_Taxi_Deployment_Guide.pdf (Stage 09, Steps 1-4).

All code, logs and tables are read from the project files, and the tests are run while
building, so the guide always matches what is on disk.
Run from the project root (ds_env activated):
    python scripts/build_stage_09_guide.py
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

OUT = ROOT / "docs" / "guides" / "09_NYC_Taxi_Deployment_Guide.pdf"
GUIDE_DATE = "2026-12-07"
CFG = load_config()
DEP = CFG["deployment"]
TABLES, MODELS = get_path(CFG, "tables"), get_path(CFG, "models")
GROUP_NAMES = {"normal": "normal", "LGA": "LaGuardia", "EWR": "Newark"}

STEPS = [
    "Quote service with the Stage 08 rules; price ranges; training/serving parity test",
    "FastAPI service (POST /quote, /health, /model-info) and the HTTP latency test",
    "Streamlit demo app: form, quote, range, warnings, map",
    "Report, README and this guide",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def ranges_table() -> list:
    groups = json.loads((MODELS / DEP["ranges_file"]).read_text(encoding="utf-8"))["groups"]
    rows = [[GROUP_NAMES[g], f"${r['low_offset']:+.2f} / ${r['high_offset']:+.2f}", f"{r['trips']:,}",
             f"{r['coverage']:.1%}", f"{r['within_band_rate']:.1%}"] for g, r in groups.items()]
    return table(["Group", "Range around quote", "Trips", "Inside range", "Within $2.50"],
                 rows, [30, 45, 25, 30, 30])


def latency_table() -> list:
    lat = pd.read_csv(TABLES / "stage_09_latency.csv")
    rows = [[escape(r.measure), f"{r.p50_ms:.1f}", f"{r.p95_ms:.1f}", f"{r.p99_ms:.1f}", f"{r.max_ms:.1f}",
             "MET" if r.p95_meets_target else "NOT MET"] for r in lat.itertuples()]
    return table(["Measure (ms)", "p50", "p95", "p99", "Max", f"< {DEP['latency_ms_max']} ms"],
                 rows, [50, 20, 20, 20, 20, 30])


def build() -> None:
    pytest_output = run_pytest(ROOT, ["tests"])
    passed_line = pytest_output.splitlines()[-1].strip("= ") if pytest_output else "-"
    lat = pd.read_csv(TABLES / "stage_09_latency.csv").set_index("measure").iloc[0]

    story = cover_page("Stage 09 - Deployment Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 09, Steps 1 - 4 (all completed)"),
        ("Result", f"Quote API and demo app with the Stage 08 'Go with limits' rules; quotes equal "
                   f"the Stage 08 predictions (parity test); p95 {lat.p95_ms:.1f} ms per quote over "
                   f"HTTP (target < {DEP['latency_ms_max']} ms); tests: {passed_line}"),
        ("Next", "Stage 10 - Monitoring & Final Report"),
    ])

    story.append(P("Overview", "h1"))
    story.append(P(
        "<b>Deployment</b> turns the tested model into something people can use: a passenger "
        "enters pickup, dropoff and time and gets an upfront fare with a price range. Stage 08 "
        "decided <b>Go with limits</b>; this stage puts those limits into code."))
    story += bullets([
        "<b>Same features as training:</b> the service builds the 14 features with the training SQL.",
        "<b>Honest ranges:</b> wider for LaGuardia and Newark, from validation-week errors.",
        "<b>No quote where the model is weak:</b> over 20 miles, or outside New York City.",
        "<b>Fast:</b> one quote well under 100 ms (Stage 01 target).",
    ])
    story.append(P("Stage 09 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)], [14, 120, 30])
    story.append(PageBreak())

    cfg_text = read("configs/config.yaml")
    story += step(
        1, "The quote service, price ranges and the parity test",
        mono("QuoteService") + " takes one trip (pickup, dropoff, time), checks the rules, builds "
        "the features, predicts and adds the price range of the trip group. "
        + mono("run_stage_09_quote_ranges.py") + " measures the ranges on the validation week.",
        ["<b>Four statuses:</b> ok, wide_range (LaGuardia, Newark), no_quote (same place or "
         "over 20 miles), refused (invalid input or outside NYC).",
         "<b>Ranges</b> = 10th and 90th percentile of the model error per group, so about 80% "
         "of real fares fall inside. The test month is not used.",
         "<b>Parity test:</b> 1,000 saved test trips are rebuilt from their booking inputs only; "
         "the service gives the same features and the same quote (within 1e-6) as Stage 08. "
         "This rules out training/serving skew."],
        files=[("configs\\config.yaml (Stage 09 section)",
                cfg_text[cfg_text.index("# Stage 09 - Deployment") - 63:]),
               ("src\\nyc_taxi_fare\\serving\\quote.py", read("src/nyc_taxi_fare/serving/quote.py")),
               ("scripts\\run_stage_09_quote_ranges.py", read("scripts/run_stage_09_quote_ranges.py")),
               ("tests\\unit\\test_quote_service.py", read("tests/unit/test_quote_service.py")),
               ("tests\\integration\\test_quote_parity.py", read("tests/integration/test_quote_parity.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\run_stage_09_quote_ranges.py")],
        extra=[P("Price ranges (validation week)", "h2"), ranges_table(),
               note("<b>Check:</b> LaGuardia 70.6% and Newark 52.5% within $2.50 on the validation "
                    "week agree with the independent test month (69.2% and 51.6%, Stage 08). "
                    "The ranges are wider above the quote because the model under-quotes more "
                    "often (traffic).")],
        result=code(read("logs/stage_09_quote_ranges.log"), "logs\\stage_09_quote_ranges.log"),
    )

    story += step(
        2, "The API and the latency test",
        mono("app\\api.py") + " is a FastAPI service. The model is loaded once at start-up. "
        + mono("POST /quote") + " returns the quote; " + mono("GET /health") + " and "
        + mono("GET /model-info") + " show status, test results, rules and ranges.",
        ["<b>Input validation:</b> Pydantic rejects text, impossible coordinates or a missing "
         "field with HTTP 422 before the model is called.",
         "<b>Interactive docs</b> at http://127.0.0.1:8000/docs (generated by FastAPI).",
         "<b>Latency test:</b> starts a real server, sends 20 warm-up and 500 timed quotes one at "
         "a time, and stops the server."],
        files=[("app\\api.py", read("app/api.py")),
               ("tests\\integration\\test_api.py", read("tests/integration/test_api.py")),
               ("scripts\\run_stage_09_latency_test.py", read("scripts/run_stage_09_latency_test.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "uvicorn app.api:app --host 127.0.0.1 --port 8000\n"
                   "python scripts\\run_stage_09_latency_test.py")],
        extra=[P("Latency (500 quotes)", "h2"), latency_table(),
               note("<b>Target met with room to spare:</b> even the slowest quote is under 100 ms. "
                    "Most of the time is the DuckDB feature query; start-up takes about 5 s.")],
        result=code(read("logs/stage_09_latency_test.log"), "logs\\stage_09_latency_test.log"),
    )

    story += step(
        3, "The Streamlit demo app",
        mono("app\\streamlit_app.py") + " is a one-page app: choose pickup and dropoff (9 named "
        "places or your own coordinates), date and time; see the fare, range, group, warnings "
        "and a map (blue = pickup, orange = dropoff).",
        ["<b>Same service as the API</b>, so the numbers are identical (tested).",
         "<b>Model cached</b> with " + mono("st.cache_resource") + ": loaded once per server.",
         "<b>Tested headless</b> with Streamlit's own " + mono("AppTest") + ": JFK flat fare, "
         "LaGuardia warning, no quote for the same place, refused outside NYC."],
        files=[("app\\streamlit_app.py", read("app/streamlit_app.py")),
               ("tests\\integration\\test_streamlit_app.py", read("tests/integration/test_streamlit_app.py"))],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "streamlit run app\\streamlit_app.py")],
    )

    story += step(
        4, "Report, README, guide",
        mono("docs\\deployment_report.md") + " holds how a quote is made, the ranges, the evidence, "
        "the speed, decisions DP-1..DP-5 and the known limits. README: Stage 09 = Done, run "
        "commands 16-19.",
        ["<b>The guide runs the whole test suite</b> while it is built, so the result below is "
         "current."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\npython scripts\\build_stage_09_guide.py")],
        result=code(pytest_output, "pytest output (all tests, run while building this guide)")
        + [P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    story.append(P("Known limitations", "h1"))
    story += table(["Limitation", "What it means"], [
        ["Straight-line distance", "Road closures and live traffic are not known"],
        ["Trained on 2015-2016 fares", "Retrain on recent data before any real use"],
        ["Tolls and tips not quoted", "Same as the training target"],
        ["No login, rate limit or HTTPS", "Local demo only (127.0.0.1)"],
        ["One process, one DuckDB connection", "Run several workers for many users"],
    ], [70, 95])

    tree = ["nyc-taxi-fare-prediction\\",
            T + "app\\                               NEW",
            V + T + "__init__.py",
            V + T + "api.py                          FastAPI service",
            V + L + "streamlit_app.py                demo app",
            T + "configs\\config.yaml                 + deployment section",
            T + "docs\\deployment_report.md          NEW",
            T + "docs\\guides\\" + OUT.name,
            T + "logs\\stage_09_quote_ranges.log, stage_09_latency_test.log",
            T + "models\\quote_ranges.json           price range per trip group",
            T + "reports\\tables\\stage_09_latency.csv",
            T + "scripts\\",
            V + T + "build_stage_09_guide.py",
            V + T + "run_stage_09_latency_test.py",
            V + L + "run_stage_09_quote_ranges.py",
            T + "src\\nyc_taxi_fare\\serving\\        NEW subpackage: quote.py",
            L + "tests\\  unit: test_quote_service; integration: test_quote_parity, test_api, "
                "test_streamlit_app"]
    story.append(P("New and changed files in Stage 09", "h1"))
    story += code("\n".join(tree))

    story.append(P("Lessons learned", "h1"))
    story += table(["Lesson", "Why it matters"], [
        ["Serve with the training feature code", "Skew is the most common deployment bug; a test proves there is none"],
        ["Put business limits in code", "Stage 08 findings became rules a user can see"],
        ["Ranges from validation, not test", "The test month stays an honest check"],
        ["Measure latency through real HTTP", "Includes the network and JSON, as a user sees it"],
    ], [65, 100])

    story.append(P("Next: Stage 10 - Monitoring & Final Report", "h1"))
    story += bullets([
        "What to watch: quote-vs-meter error by group, share of no_quote and refused, input "
        "drift (distance and hour mix), latency.",
        "When to retrain.",
        "Final project report.",
        "Guide: 10_NYC_Taxi_Monitoring_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 09 - Deployment Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
