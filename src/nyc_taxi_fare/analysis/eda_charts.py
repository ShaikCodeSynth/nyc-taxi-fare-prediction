"""EDA charts (Stage 05): one function per figure, saved as PNG.

Design rules (dataviz method, reference palette, light mode):
- colour by job: one series -> slot 1 blue; two series -> blue, orange; never more
  than three categorical hues (the reference palette's all-pairs validated set)
- magnitude (density) -> one-hue blue ramp, light -> dark
- thin marks, hairline solid grid, recessive axes, text in ink colours, never in
  series colours; one y-axis per panel (two measures -> two panels)
- every chart has a table twin in reports/tables/stage_05_*.csv
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")                      # files only, no window

import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

# ---------------------------------------------------------------- palette (reference instance)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"           # categorical slots 1-3
INK, INK_2 = "#191919", "#666666"                              # primary / secondary text
GRID, AXIS, SURFACE = "#e7e7e7", "#c2c2c2", "#ffffff"
BLUE_RAMP = LinearSegmentedColormap.from_list(
    "blue_seq", ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DPI = 150

plt.rcParams.update({
    "font.family": ["Segoe UI", "Arial", "sans-serif"],
    "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlecolor": INK, "axes.labelcolor": INK_2, "axes.edgecolor": AXIS,
    "axes.linewidth": 0.8, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "grid.linestyle": "-", "axes.axisbelow": True, "xtick.color": INK_2, "ytick.color": INK_2,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "legend.labelcolor": INK, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    "lines.linewidth": 2,
    "text.parse_math": False,             # '$' is a dollar sign here, not math markup
})
BAR_WIDTH = 0.55                          # thin marks


def _plain_log_colorbar(cb) -> None:
    """Log colour bar with plain labels (1, 10, 100, 1,000) instead of math markup."""
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    cb.ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    cb.outline.set_visible(False)


def _finish(fig, title: str, subtitle: str, out: Path) -> Path:
    """Figure title + subtitle in ink colours, tight layout, save, close.

    Positions are set in inches, so the spacing is the same on every figure height.
    """
    h = fig.get_figheight()
    fig.suptitle(title, x=0.01, y=1 - 0.08 / h, ha="left", va="top", fontsize=13,
                 fontweight="bold", color=INK)
    fig.text(0.01, 1 - 0.38 / h, subtitle, ha="left", va="top", fontsize=9.5, color=INK_2)
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.7 / h))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=DPI, bbox_inches="tight", pad_inches=0.15)   # never clip labels
    plt.close(fig)
    return out


def _weighted(df: pd.DataFrame, by: str, value: str) -> pd.Series:
    """Trip-weighted mean of per-cell medians (cells = weekday x hour)."""
    return df.groupby(by).apply(lambda g: np.average(g[value], weights=g["trips"]),
                                include_groups=False)


# ---------------------------------------------------------------- 01 Q1
def fare_distribution(sample: pd.DataFrame, median_fare: float, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(sample["fare_amount"].clip(upper=80), bins=np.arange(2.5, 80.5, 0.5),
            color=BLUE, edgecolor=SURFACE, linewidth=0.3)
    ax.axvline(median_fare, color=INK, linewidth=1)
    ax.annotate(f"median ${median_fare:.2f}", (median_fare, ax.get_ylim()[1] * 0.92),
                xytext=(6, 0), textcoords="offset points", color=INK, fontsize=9)
    jfk = (sample["fare_amount"] == 52).sum()
    ax.annotate(f"$52 spike: JFK flat fare\n({jfk:,} trips in the sample)", (52, jfk),
                xytext=(14, 10), textcoords="offset points", color=INK, fontsize=9,
                arrowprops={"arrowstyle": "-", "color": INK_2, "linewidth": 0.8})
    ax.set_xlabel("Fare amount (USD, values above $80 shown at $80)")
    ax.set_ylabel("Trips in sample")
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax.set_xlim(0, 82)
    return _finish(fig, "Most fares are small; the distribution has a long right tail",
                   f"Q1 - fare_amount, random sample of {len(sample):,} training trips "
                   "(Jan-Feb 2016), $0.50 bins", out)


# ---------------------------------------------------------------- 02 Q1
def fare_vs_distance(sample: pd.DataFrame, slope: float, intercept: float, corr: float,
                     out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.6))
    s = sample[(sample.trip_distance <= 25) & (sample.fare_amount <= 90)]
    hb = ax.hexbin(s["trip_distance"], s["fare_amount"], gridsize=70, cmap=BLUE_RAMP,
                   norm=LogNorm(), mincnt=1, linewidths=0)
    x = np.array([0, 25])
    ax.plot(x, intercept + slope * x, color=INK, linewidth=1.5)
    ax.annotate(f"linear fit: ${intercept:.2f} + ${slope:.2f} per mile   (r = {corr:.3f})",
                (25, intercept + slope * 25), xytext=(-8, 8), textcoords="offset points",
                ha="right", color=INK, fontsize=9)
    ax.axhline(52, color=INK_2, linewidth=0.8)
    ax.annotate("$52 JFK flat fare", (0.3, 52), xytext=(0, 4), textcoords="offset points",
                color=INK_2, fontsize=9)
    cb = fig.colorbar(hb, ax=ax, pad=0.01)
    cb.set_label("Trips per cell (log scale)", color=INK_2)
    _plain_log_colorbar(cb)
    ax.set_xlabel("Trip distance (miles)")
    ax.set_ylabel("Fare amount (USD)")
    ax.grid(False)
    return _finish(fig, "Fare grows almost linearly with distance",
                   f"Q1 - density of {len(s):,} sampled trips up to 25 miles and $90; "
                   "fit and r on all training trips", out)


# ---------------------------------------------------------------- 03 Q2
def fare_per_mile_by_hour(time_table: pd.DataFrame, out: Path) -> Path:
    t = time_table.assign(day_type=np.where(time_table.weekday <= 5, "Weekday (Mon-Fri)",
                                            "Weekend (Sat-Sun)"))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.8), sharex=True)
    for (label, g), color in zip(t.groupby("day_type"), (BLUE, ORANGE)):
        fpm = _weighted(g, "hour", "fare_per_mile_median")
        spd = _weighted(g, "hour", "speed_mph_median")
        a1.plot(fpm.index, fpm.values, color=color, label=label)
        a2.plot(spd.index, spd.values, color=color, label=label)
        a1.annotate(label.split()[0], (23, fpm.iloc[-1]), xytext=(4, 0),
                    textcoords="offset points", color=INK, fontsize=8.5, va="center")
    a1.set_title("Median fare per mile (USD)", loc="left")
    a2.set_title("Median speed (mph)", loc="left")
    for ax in (a1, a2):
        ax.set_xticks(range(0, 24, 3))
        ax.set_xlabel("Pickup hour")
    a2.legend(loc="upper right")
    return _finish(fig, "Slow daytime traffic makes each mile about 50% more expensive",
                   "Q2 - training trips by pickup hour; trip-weighted median per weekday x hour "
                   "cell", out)


# ---------------------------------------------------------------- 04 Q2
def trips_and_fare_by_weekday(time_table: pd.DataFrame, out: Path) -> Path:
    trips = time_table.groupby("weekday")["trips"].sum()
    fare = _weighted(time_table, "weekday", "fare_median")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6))
    labels = [WEEKDAYS[d - 1] for d in trips.index]
    a1.bar(labels, trips.values / 1e6, color=BLUE, width=BAR_WIDTH)
    a2.bar(labels, fare.values, color=BLUE, width=BAR_WIDTH)
    a1.set_title("Trips (millions)", loc="left")
    a2.set_title("Median fare (USD)", loc="left")
    a2.set_ylim(0, fare.max() * 1.25)
    for ax in (a1, a2):
        ax.grid(axis="x", visible=False)
    return _finish(fig, "Weekday changes how many trips there are, not what they cost",
                   "Q2 - training trips by pickup weekday (Jan-Feb 2016)", out)


# ---------------------------------------------------------------- 05 Q3
def airport_fares(airport_table: pd.DataFrame, out: Path) -> Path:
    order = ["JFK", "LGA", "EWR", "none"]
    names = {"JFK": "JFK", "LGA": "LaGuardia", "EWR": "Newark", "none": "Not an airport"}
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(order))
    w = 0.34
    tables = {}
    for i, (direction, color) in enumerate((("pickup", BLUE), ("dropoff", ORANGE))):
        d = airport_table[airport_table.direction == direction].set_index("airport").reindex(order)
        tables[direction] = d
        ax.bar(x + (i - 0.5) * (w + 0.02), d["fare_median"], width=w, color=color,
               label=f"Trip {'starts' if direction == 'pickup' else 'ends'} here")
    ax.axhline(52, color=INK, linewidth=1)
    ax.annotate("JFK flat fare $52", (1.5, 52), xytext=(0, 4), textcoords="offset points",
                color=INK, fontsize=9, ha="center")
    # trip counts go under the names: they never fit inside short bars
    ticks = [f"{names[a]}\nstarts {int(tables['pickup'].loc[a, 'trips']):,}"
             f"\nends {int(tables['dropoff'].loc[a, 'trips']):,}" for a in order]
    ax.set_xticks(x, ticks)
    ax.set_ylabel("Median fare (USD)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    return _finish(fig, "Airport trips are a separate price group; JFK is a flat $52",
                   "Q3 - median fare of training trips starting or ending inside each airport "
                   "box; trip counts under the names (EWR pickups are rare)", out)


# ---------------------------------------------------------------- 06 Q4
def fare_by_passenger_count(pass_table: pd.DataFrame, out: Path) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6))
    labels = pass_table["passenger_count"].astype(str)
    a1.bar(labels, pass_table["trips_pct"], color=BLUE, width=BAR_WIDTH)
    a2.bar(labels, pass_table["fare_per_mile_median"], color=BLUE, width=BAR_WIDTH)
    a1.set_title("Share of trips (%)", loc="left")
    a2.set_title("Median fare per mile (USD)", loc="left")
    a2.set_ylim(0, pass_table["fare_per_mile_median"].max() * 1.25)
    for ax in (a1, a2):
        ax.set_xlabel("Passenger count")
        ax.grid(axis="x", visible=False)
    return _finish(fig, "Passenger count does not change the price",
                   "Q4 - training trips; the meter charges the same per mile for 1 to 6 "
                   "passengers", out)


# ---------------------------------------------------------------- 07 Q5
def drift_2015_vs_2016(samples: dict[str, pd.DataFrame], out: Path) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6))
    for (label, s), color in zip(samples.items(), (BLUE, ORANGE)):
        a1.hist(s["fare_amount"].clip(upper=60), bins=np.arange(2.5, 60.5, 1), density=True,
                histtype="step", color=color, linewidth=1.6, label=label)
        fpm = s["fare_amount"] / s["trip_distance"]
        a2.hist(fpm[fpm <= 12], bins=np.arange(0, 12.5, 0.5), density=True, histtype="step",
                color=color, linewidth=1.6, label=label)
    a1.set_title("Fare (USD; above $60 shown at $60)", loc="left")
    a2.set_title("Fare per mile (USD; trips up to $12 per mile)", loc="left")
    a1.legend(loc="upper right")
    return _finish(fig, "January 2015 and January 2016 look almost the same",
                   "Q5 - drift check on clean data; random sample per month, distributions "
                   "normalised", out)


# ---------------------------------------------------------------- 08 Q6
def quarantine_share_by_hour(by_hour: pd.DataFrame, by_vendor: pd.DataFrame, out: Path) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"width_ratios": [2.2, 1]})
    a1.plot(by_hour["hour"], by_hour["quarantine_pct"], color=BLUE, label="All rules")
    a1.plot(by_hour["hour"], by_hour["gps_removed_pct"], color=ORANGE, label="GPS (DQ-01)")
    a1.set_xticks(range(0, 24, 3))
    a1.set_xlabel("Pickup hour")
    a1.set_ylim(0, by_hour["quarantine_pct"].max() * 1.2)
    a1.set_title("Rows quarantined by hour (%)", loc="left")
    a1.legend(loc="upper right")
    x = np.arange(len(by_vendor))
    a2.bar(x - 0.2, by_vendor["quarantine_pct"], width=0.38, color=BLUE)
    a2.bar(x + 0.2, by_vendor["gps_removed_pct"], width=0.38, color=ORANGE)
    for xi, (q, g) in enumerate(zip(by_vendor["quarantine_pct"], by_vendor["gps_removed_pct"])):
        a2.annotate(f"{q:.2f}%", (xi - 0.2, q), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=8.5, color=INK)
        a2.annotate(f"{g:.2f}%", (xi + 0.2, g), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=8.5, color=INK)
    a2.set_xticks(x, [f"Vendor {int(v)}" for v in by_vendor["vendor"]])
    a2.set_title("By vendor (%)", loc="left")
    a2.set_ylim(0, by_vendor["quarantine_pct"].max() * 1.25)
    a2.grid(axis="x", visible=False)
    g = by_vendor.set_index("vendor")["gps_removed_pct"]
    worst = int(g.idxmax())
    return _finish(fig, f"GPS errors are spread evenly over the day, but Vendor {worst} has "
                        f"{g.max() / g.min():.1f}x more",
                   "Q6 - risk R-1: share of training-month rows sent to quarantine", out)


# ---------------------------------------------------------------- 09 context for Q3
def pickup_density_map(sample: pd.DataFrame, airports: dict[str, list[float]],
                       bounds: dict, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 8))
    h = ax.hist2d(sample["pickup_longitude"], sample["pickup_latitude"], bins=400,
                  range=[[bounds["lon_min"], bounds["lon_max"]],
                         [bounds["lat_min"], bounds["lat_max"]]],
                  cmap=BLUE_RAMP, norm=LogNorm(), cmin=1)
    for name, (lat0, lat1, lon0, lon1) in airports.items():
        ax.add_patch(Rectangle((lon0, lat0), lon1 - lon0, lat1 - lat0, fill=False,
                               edgecolor=INK, linewidth=1))
        ax.annotate(name, (lon1, lat1), xytext=(3, 2), textcoords="offset points",
                    color=INK, fontsize=9, fontweight="bold")
    cb = fig.colorbar(h[3], ax=ax, pad=0.01, shrink=0.8)
    cb.set_label("Pickups per cell (log scale)", color=INK_2)
    _plain_log_colorbar(cb)
    ax.set_aspect(1 / np.cos(np.radians(40.75)))        # equal distances east-west / north-south
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.grid(False)
    return _finish(fig, "Where trips start: Manhattan, plus the airports",
                   f"Pickup locations of {len(sample):,} sampled training trips; boxes = "
                   "airport areas used in Q3", out)
