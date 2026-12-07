"""Monitoring charts (Stage 10): one function per figure, saved as PNG.

Same design rules and palette as the earlier charts: reference month = blue, new month =
orange; limits are dashed ink lines with a label. Titles are passed in by the runner and
written from the results (the Stage 08 lesson). Every chart has a table twin in
reports/tables/stage_10_*.csv.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.ticker
import numpy as np
import pandas as pd

from nyc_taxi_fare.analysis.eda_charts import BAR_WIDTH, BLUE, INK, INK_2, ORANGE, _finish, plt

FEATURE_LABELS = {"haversine_miles": "Distance", "hour": "Hour", "day_of_week": "Day of week",
                  "trip_group": "Trip group"}


def _limit(ax, y: float, label: str, x0: float, x1: float) -> None:
    """Dashed limit line; its label sits in a right-hand margin, clear of the bars."""
    ax.hlines(y, x0, x1, color=INK, linewidth=1, linestyle="--")
    ax.set_xlim(x0, x1 + 0.95)
    ax.annotate(label, (x1, y), xytext=(4, 0), textcoords="offset points", ha="left",
                va="center", fontsize=9, color=INK)


def _pair(ax, groups: list[str], ref: list[float], cur: list[float], labels: tuple[str, str],
          fmt: str, inside: bool = False) -> None:
    """Paired bars; values above the bars, or at the foot of the bars (white) when limit
    lines run close to the bar tops."""
    x = np.arange(len(groups))
    w = 0.36
    for off, vals, color, lab in ((-0.19, ref, BLUE, labels[0]), (0.19, cur, ORANGE, labels[1])):
        ax.bar(x + off, vals, width=w, color=color, label=lab)
        for xi, v in zip(x, vals):
            if inside:
                ax.annotate(fmt.format(v), (xi + off, 0), xytext=(0, 6), textcoords="offset points",
                            ha="center", va="bottom", fontsize=10, color="white", fontweight="bold")
            else:
                ax.annotate(fmt.format(v), (xi + off, v), xytext=(0, 3), textcoords="offset points",
                            ha="center", va="bottom", fontsize=9, color=INK)
    ax.set_xticks(x, groups)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(0, 1.22)
    ax.set_yticks(np.arange(0, 1.01, 0.2))
    ax.legend(loc="upper left", ncol=2)


# ---------------------------------------------------------------- 01
def input_drift(checks: pd.DataFrame, warning: float, alert: float, title: str, subtitle: str,
                out: Path) -> Path:
    psi = checks[checks.check == "input_psi"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(psi))
    ax.bar(x, psi["value"], width=BAR_WIDTH, color=ORANGE)
    for xi, v in zip(x, psi["value"]):
        ax.annotate(f"{v:.3f}", (xi, v), xytext=(0, 3), textcoords="offset points", ha="center",
                    fontsize=9, color=INK)
    ax.set_ylim(0, max(alert * 1.2, psi["value"].max() * 1.2))
    _limit(ax, warning, f"warning {warning}", -0.5, len(psi) - 0.5)
    _limit(ax, alert, f"alert {alert}", -0.5, len(psi) - 0.5)
    ax.set_xticks(x, [FEATURE_LABELS.get(f, f) for f in psi["scope"]])
    ax.set_ylabel("PSI (new month vs reference)")
    ax.grid(axis="x", visible=False)
    return _finish(fig, title, subtitle, out)


# ---------------------------------------------------------------- 02
def accuracy_by_group(rates: pd.DataFrame, target: float, labels: tuple[str, str], title: str,
                      subtitle: str, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.8))
    names = [f"{g}\n{n:,} trips" for g, n in zip(rates["group"], rates["trips_current"])]
    _pair(ax, names, rates["rate_reference"], rates["rate_current"], labels, "{:.0%}")
    _limit(ax, target, f"target {target:.0%}\n(all trips)", -0.5, len(rates) - 0.5)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylabel("Quotes within ±$2.50 of the meter fare")
    return _finish(fig, title, subtitle, out)


# ---------------------------------------------------------------- 03
def range_coverage(cov: pd.DataFrame, expected: float, warning: float, labels: tuple[str, str],
                   title: str, subtitle: str, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.8))
    names = [{"normal": "normal (incl. JFK)"}.get(g, g) for g in cov["group"]]
    _pair(ax, names, cov["coverage_reference"], cov["coverage_current"], labels, "{:.0%}", inside=True)
    _limit(ax, expected, f"expected {expected:.0%}", -0.5, len(cov) - 0.5)
    _limit(ax, warning, f"warning below {warning:.0%}", -0.5, len(cov) - 0.5)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylabel("Meter fares inside the quoted range")
    return _finish(fig, title, subtitle, out)
