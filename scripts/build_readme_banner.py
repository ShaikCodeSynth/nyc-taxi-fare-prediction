"""Build docs/assets/banner.png - the banner at the top of the README.

The four headline numbers are read from the saved results, so the banner always
matches the project (test month, latency test, monitoring run).
Run from the project root (ds_env activated):
    python scripts/build_readme_banner.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402

OUT = ROOT / "docs" / "assets" / "banner.png"
NAVY, CARD, WHITE, MUTED = "#0f1b2d", "#17263d", "#ffffff", "#a9b8cc"
ACCENTS = ["#257de0", "#f47230", "#2bb673", "#8b5cf6"]     # blue, orange, green, violet


def headline_numbers() -> list[tuple[str, str]]:
    cfg = load_config()
    guard = json.loads((get_path(cfg, "models") / cfg["evaluation"]["guard_file"]).read_text(encoding="utf-8"))
    lat = pd.read_csv(get_path(cfg, "tables") / "stage_09_latency.csv").iloc[0]
    rows = guard["rows"]
    return [(f"{guard['metrics']['within_band_rate']:.1%}", "of quotes within ±$2.50"),
            (f"${guard['metrics']['mae']:.2f}", f"mean error · {guard['targets_met']}/7 targets met"),
            (f"{guard['gain_over_baseline']:.0%}", "better than the baseline"),
            (f"{lat.p95_ms:.0f} ms", "per quote over HTTP (p95)")], rows


def build() -> Path:
    tiles, rows = headline_numbers()
    fig = plt.figure(figsize=(12, 4), dpi=150, facecolor=NAVY)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 4)
    ax.axis("off")

    # colour stripe across the top
    for i, c in enumerate(ACCENTS):
        ax.add_patch(plt.Rectangle((i * 3, 3.92), 3, 0.08, color=c, lw=0))

    ax.text(0.5, 3.25, "NYC Taxi Upfront Fare Prediction", color=WHITE, fontsize=27,
            fontweight="bold", va="center")
    ax.text(0.5, 2.68, "Know the price before the ride  ·  47M trips  ·  DuckDB · LightGBM · "
            "FastAPI · Streamlit", color=MUTED, fontsize=13, va="center")

    w, h, gap, x0, y0 = 2.6, 1.55, 0.2, 0.5, 0.55
    for i, ((value, label), color) in enumerate(zip(tiles, ACCENTS)):
        x = x0 + i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                    facecolor=CARD, edgecolor="none"))
        ax.add_patch(FancyBboxPatch((x, y0), 0.09, h, boxstyle="round,pad=0,rounding_size=0.04",
                                    facecolor=color, edgecolor="none"))
        ax.text(x + 0.3, y0 + 1.0, value, color=color, fontsize=26, fontweight="bold", va="center")
        ax.text(x + 0.3, y0 + 0.38, label, color=WHITE, fontsize=10.5, va="center")

    ax.text(11.5, 0.22, f"Tested once on an unseen month: March 2016, {rows:,} trips",
            color=MUTED, fontsize=9, ha="right", va="center")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, facecolor=NAVY)
    plt.close(fig)
    return OUT


SOCIAL = ROOT / "docs" / "assets" / "social_preview.png"
REPO = "github.com/ShaikCodeSynth/nyc-taxi-fare-prediction"


def build_social() -> Path:
    """1280 x 640 image for GitHub Settings > Social preview (shown when the link is shared)."""
    tiles, rows = headline_numbers()
    fig = plt.figure(figsize=(12.8, 6.4), dpi=100, facecolor=NAVY)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 12.8)
    ax.set_ylim(0, 6.4)
    ax.axis("off")
    for i, c in enumerate(ACCENTS):
        ax.add_patch(plt.Rectangle((i * 3.2, 6.28), 3.2, 0.12, color=c, lw=0))
    ax.text(0.7, 5.45, "NYC Taxi Upfront Fare Prediction", color=WHITE, fontsize=34,
            fontweight="bold", va="center")
    ax.text(0.7, 4.8, "End-to-end machine learning: 47M trips → model → API → monitoring",
            color=MUTED, fontsize=16, va="center")
    w, h, gap = 5.55, 1.45, 0.3
    for i, ((value, label), color) in enumerate(zip(tiles, ACCENTS)):
        x = 0.7 + (i % 2) * (w + gap)
        y = 2.55 - (i // 2) * (h + gap)
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.14",
                                    facecolor=CARD, edgecolor="none"))
        ax.add_patch(FancyBboxPatch((x, y), 0.11, h, boxstyle="round,pad=0,rounding_size=0.05",
                                    facecolor=color, edgecolor="none"))
        ax.text(x + 0.4, y + h / 2, value, color=color, fontsize=34, fontweight="bold", va="center")
        ax.text(x + 2.55, y + h / 2, label, color=WHITE, fontsize=14, va="center")
    ax.text(0.7, 0.38, "DuckDB · LightGBM · FastAPI · Streamlit · 290 tests", color=MUTED,
            fontsize=13, va="center")
    ax.text(12.1, 0.38, REPO, color=MUTED, fontsize=13, ha="right", va="center")
    fig.savefig(SOCIAL, facecolor=NAVY)
    plt.close(fig)
    return SOCIAL


if __name__ == "__main__":
    print(f"Saved: {build().relative_to(ROOT)}")
    print(f"Saved: {build_social().relative_to(ROOT)}")
