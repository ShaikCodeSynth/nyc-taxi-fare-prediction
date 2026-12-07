"""Evaluation charts (Stage 08): one function per figure, saved as PNG.

Same design rules and palette as the Stage 05 charts (analysis.eda_charts):
selected model = blue, baseline = orange; one y-axis per panel; every chart has a
table twin in reports/tables/stage_08_*.csv.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.ticker
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm

from nyc_taxi_fare.analysis.eda_charts import (
    AXIS, BAR_WIDTH, BLUE, BLUE_RAMP, INK, INK_2, ORANGE, _finish, _plain_log_colorbar, plt,
)

LABELS = {"selected": "Selected model (LightGBM)", "baseline": "Baseline (straight line)"}
COLORS = {"selected": BLUE, "baseline": ORANGE}


def _pair_bars(ax, labels: list[str], seg: pd.DataFrame, metric: str, scale: float = 1.0) -> None:
    x = np.arange(len(labels))
    w = 0.36
    for i, m in enumerate(("selected", "baseline")):
        ax.bar(x + (i - 0.5) * (w + 0.02), seg[f"{metric}_{m}"] * scale, width=w,
               color=COLORS[m], label=LABELS[m])
    ax.set_xticks(x, labels)
    ax.grid(axis="x", visible=False)


# ---------------------------------------------------------------- 01
def predicted_vs_actual(sample: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.6, 7.2))
    s = sample[(sample.fare_amount <= 80) & (sample.pred_selected <= 80)]
    hb = ax.hexbin(s["fare_amount"], s["pred_selected"], gridsize=80, cmap=BLUE_RAMP,
                   norm=LogNorm(), mincnt=1, linewidths=0)
    ax.plot([0, 80], [0, 80], color=INK, linewidth=1)
    ax.annotate("perfect quote", (70, 70), xytext=(-6, 6), textcoords="offset points",
                ha="right", color=INK, fontsize=9)
    cb = fig.colorbar(hb, ax=ax, pad=0.02)
    cb.set_label("Trips per cell (log scale)", color=INK_2)
    _plain_log_colorbar(cb)
    ax.set_xlabel("Actual meter fare (USD)")
    ax.set_ylabel("Quoted fare - selected model (USD)")
    ax.set_xlim(0, 80)
    ax.set_ylim(0, 80)
    ax.grid(False)
    return _finish(fig, "Quotes follow the meter fare closely on the unseen test month",
                   f"March 2016 test month - random sample of {len(sample):,} trips "
                   "(fares and quotes up to $80)", out)


# ---------------------------------------------------------------- 02
def error_distribution(sample: pd.DataFrame, band: float, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5))
    bins = np.arange(-15, 15.25, 0.25)
    for m in ("selected", "baseline"):
        err = (sample[f"pred_{m}"] - sample["fare_amount"]).clip(-15, 15)
        ax.hist(err, bins=bins, density=True, histtype="step", color=COLORS[m],
                linewidth=1.6, label=LABELS[m])
    for b in (-band, band):
        ax.axvline(b, color=INK_2, linewidth=0.8, linestyle="--")
    ax.annotate(f"±${band:.2f} band", (band, ax.get_ylim()[1] * 0.9), xytext=(5, 0),
                textcoords="offset points", color=INK_2, fontsize=9)
    ax.set_xlabel("Quote error = quote - meter fare (USD; beyond ±$15 shown at ±$15)")
    ax.set_ylabel("Share of trips (density)")
    ax.legend(loc="upper left")
    return _finish(fig, "The model's errors are much narrower than the baseline's",
                   f"March 2016 test month - random sample of {len(sample):,} trips; "
                   "$0.25 bins", out)


# ---------------------------------------------------------------- 03
def error_by_distance(seg: pd.DataFrame, out: Path) -> Path:
    d = seg[seg.segment == "distance_band"]
    names = [v.split(": ", 1)[1] for v in d["value"]]
    labels = [f"{n}\n{t / 1e6:.1f}M" if t >= 1e5 else f"{n}\n{t:,.0f}"
              for n, t in zip(names, d["trips"])]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 4.8))
    _pair_bars(a1, labels, d, "mae")
    _pair_bars(a2, labels, d, "bias")
    a2.axhline(0, color=AXIS, linewidth=0.8)
    a1.set_title("Mean absolute error (USD)", loc="left")
    a2.set_title("Mean error = bias (USD; below 0 = under-quote)", loc="left")
    for ax in (a1, a2):
        ax.set_xlabel("Straight-line distance (miles) and trips")
    a1.legend(loc="upper left")
    return _finish(fig, "Errors grow with distance up to 10 miles; the flat JFK fare makes 10-20 miles easier",
                   "March 2016 test month - all trips, by haversine distance band", out)


# ---------------------------------------------------------------- 04
def error_by_hour(seg: pd.DataFrame, out: Path) -> Path:
    h = seg[seg.segment == "hour"].assign(hour=lambda t: t["value"].astype(int))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 4.6), sharex=True)
    for m in ("selected", "baseline"):
        a1.plot(h["hour"], h[f"mae_{m}"], color=COLORS[m], label=LABELS[m])
        a2.plot(h["hour"], h[f"within_band_{m}"] * 100, color=COLORS[m], label=LABELS[m])
    a1.set_title("Mean absolute error (USD)", loc="left")
    a2.set_title("Quotes within ±$2.50 (%)", loc="left")
    a2.axhline(80, color=INK_2, linewidth=0.8, linestyle="--")
    a2.annotate("target 80%", (23, 80), xytext=(0, 4), textcoords="offset points", ha="right",
                color=INK_2, fontsize=9)
    for ax in (a1, a2):
        ax.set_xticks(range(0, 24, 3))
        ax.set_xlabel("Pickup hour")
        ax.set_ylim(bottom=0)
    a1.legend(loc="lower left")
    return _finish(fig, "Daytime traffic makes quotes harder, but every hour stays above the 80% target",
                   "March 2016 test month - all trips, by pickup hour", out)


# ---------------------------------------------------------------- 05
def error_by_group(seg: pd.DataFrame, out: Path) -> Path:
    panels = [("airport", "Airport (start or end)"), ("vendor", "Vendor (D-6)"),
              ("straight_vs_meter", "Straight line vs meter route")]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.9), gridspec_kw={"width_ratios": [4, 2, 2]})
    for ax, (name, title) in zip(axes, panels):
        g = seg[seg.segment == name]
        labels = [f"{v}\n{t:,.0f} trips" if t < 1e6 else f"{v}\n{t / 1e6:.1f}M trips"
                  for v, t in zip(g["value"], g["trips"])]
        _pair_bars(ax, labels, g, "mae")
        ax.set_title(f"{title}: MAE (USD)", loc="left", fontsize=10)
        ax.tick_params(axis="x", labelsize=8.5)
    axes[0].legend(loc="upper right")
    return _finish(fig, "Newark and LaGuardia trips are the hardest to quote; the two vendors are alike",
                   "March 2016 test month - all trips; mean absolute error per group", out)


# ---------------------------------------------------------------- 06
def feature_importance(gain: pd.DataFrame, shap: pd.DataFrame, shap_rows: int,
                       out: Path) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 5.4))
    g = gain.sort_values("gain_pct")
    s = shap.sort_values("mean_abs_contribution_usd")
    a1.barh(g["feature"], g["gain_pct"], color=BLUE, height=BAR_WIDTH)
    a2.barh(s["feature"], s["mean_abs_contribution_usd"], color=BLUE, height=BAR_WIDTH)
    a1.set_title("Share of total gain, all trees (%)", loc="left")
    a2.set_title("Mean |SHAP| contribution per quote (USD)", loc="left")
    a2.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("${x:,.2f}"))
    for ax in (a1, a2):
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", labelsize=9)
    return _finish(fig, "Distance drives the quote; location and time refine it",
                   f"Selected model - gain over all trees; SHAP on a random sample of "
                   f"{shap_rows:,} test trips", out)


# ---------------------------------------------------------------- 07
def drift_check(drift: pd.DataFrame, limit: float, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = np.arange(len(drift))
    w = 0.36
    ax.bar(x - 0.19, drift["mae_test"], width=w, color=BLUE, label="March 2016 (test)")
    ax.bar(x + 0.19, drift["mae_drift"], width=w, color=ORANGE, label="January 2015 (drift)")
    for xi, (t, d) in enumerate(zip(drift["mae_test"], drift["mae_drift"])):
        ax.annotate(f"${t:.2f}", (xi - 0.19, t), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=9, color=INK)
        ax.annotate(f"${d:.2f}  ({d / t - 1:+.1%})", (xi + 0.19, d), xytext=(0, 3),
                    textcoords="offset points", ha="center", fontsize=9, color=INK)
    sel = drift[drift.role == "selected"].iloc[0]
    xs = int(drift.index[drift.role == "selected"][0])
    lim = sel["mae_test"] * (1 + limit)
    ax.hlines(lim, xs - 0.45, xs + 0.45, color=INK, linewidth=1, linestyle="--")
    ax.annotate(f"limit +{limit:.0%} = ${lim:.2f}", (xs - 0.45, lim), xytext=(0, 4),
                textcoords="offset points", ha="left", va="bottom", fontsize=9, color=INK)
    ax.set_xticks(x, [LABELS[r] for r in drift["role"]])
    ax.set_ylabel("Mean absolute error (USD)")
    ax.set_ylim(0, drift[["mae_test", "mae_drift"]].to_numpy().max() * 1.25)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    return _finish(fig, "Drift check passed: the model is just as accurate on January 2015 as on March 2016",
                   "MAE on all test trips and a fixed random sample of 1,000,000 drift trips; the selected model must stay within the limit",
                   out)
