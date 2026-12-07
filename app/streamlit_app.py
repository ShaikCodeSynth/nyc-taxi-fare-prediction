"""NYC Taxi Upfront Fare - interactive dashboard (Stage 09).

Plan a trip in the sidebar (named places or your own coordinates, date and time) and get:
the upfront fare with its price range, a trip map, the fare for every hour of that day,
a week x hour price heatmap, the model's test-month performance and how it works.
Every number comes from the same QuoteService as the API (tested), so they are identical.

Run from the project root (ds_env activated):
    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import altair as alt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pydeck as pdk  # noqa: E402
import streamlit as st  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.serving.quote import QuoteService  # noqa: E402

REPO_URL = "https://github.com/ShaikCodeSynth/nyc-taxi-fare-prediction"
CUSTOM = "Custom coordinates"
PLACES = {                                          # (latitude, longitude)
    "Times Square": (40.7580, -73.9855),
    "Grand Central Terminal": (40.7527, -73.9772),
    "Penn Station": (40.7506, -73.9935),
    "Wall Street": (40.7069, -74.0113),
    "Columbus Circle": (40.7681, -73.9819),
    "Barclays Center (Brooklyn)": (40.6826, -73.9754),
    "JFK Airport": (40.6413, -73.7781),
    "LaGuardia Airport": (40.7730, -73.8720),
    "Newark Airport": (40.6900, -74.1700),
}
BLUE, ORANGE, GREEN, VIOLET = "#257de0", "#f47230", "#2bb673", "#8b5cf6"
NAVY, INK, INK_2, GRID = "#0f1b2d", "#1f2933", "#5b6b7f", "#e6ebf2"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
GROUP_NAMES = {"normal": "Standard trip", "LGA": "LaGuardia trip", "EWR": "Newark trip"}

CSS = f"""
<style>
.block-container {{padding-top: 1.6rem; padding-bottom: 2rem;}}
.hero {{background: linear-gradient(120deg, {NAVY} 0%, #17325a 60%, #1d4f8f 100%);
        border-radius: 16px; padding: 22px 28px 18px; color: #fff; position: relative;
        overflow: hidden; margin-bottom: 1.1rem;}}
.hero:before {{content: ""; position: absolute; left: 0; right: 0; top: 0; height: 5px;
        background: linear-gradient(90deg, {BLUE} 0 25%, {ORANGE} 25% 50%, {GREEN} 50% 75%, {VIOLET} 75% 100%);}}
.hero h1 {{font-size: 2.0rem; margin: 0 0 4px; color: #fff; font-weight: 800; letter-spacing: -0.5px;}}
.hero p {{margin: 0; color: #b9c7da; font-size: 0.98rem;}}
.hero .chips {{margin-top: 12px;}}
.hero .chip {{display: inline-block; padding: 3px 11px; margin: 0 6px 6px 0; border-radius: 999px;
        font-size: 0.78rem; font-weight: 600; background: rgba(255,255,255,0.10); color: #fff;
        border: 1px solid rgba(255,255,255,0.18);}}
div[data-testid="stMetric"] {{background: #fff; border: 1px solid {GRID}; border-radius: 14px;
        padding: 14px 18px 12px; box-shadow: 0 1px 3px rgba(15,27,45,0.06);
        border-left: 6px solid {BLUE};}}
div[data-testid="stColumn"]:nth-of-type(2) div[data-testid="stMetric"] {{border-left-color: {ORANGE};}}
div[data-testid="stColumn"]:nth-of-type(3) div[data-testid="stMetric"] {{border-left-color: {GREEN};}}
div[data-testid="stColumn"]:nth-of-type(4) div[data-testid="stMetric"] {{border-left-color: {VIOLET};}}
div[data-testid="stMetricValue"] {{font-weight: 800; color: {NAVY};}}
div[data-testid="stMetricLabel"] p {{font-weight: 600; color: {INK_2}; text-transform: uppercase;
        font-size: 0.74rem; letter-spacing: 0.6px;}}
section[data-testid="stSidebar"] {{background: #f4f7fb;}}
.small {{color: {INK_2}; font-size: 0.85rem;}}
.rc {{position: relative; background: #fff; border: 1px solid {GRID}; border-radius: 14px;
       padding: 58px 26px 64px; margin: 4px 0 10px; box-shadow: 0 1px 3px rgba(15,27,45,0.06);}}
.rc-track {{position: relative; height: 14px; border-radius: 7px; background: {GRID};}}
.rc-band {{position: absolute; top: 0; height: 14px; border-radius: 7px;
       background: linear-gradient(90deg, #fbd3bf, {ORANGE} 50%, #fbd3bf);}}
.rc-dot {{position: absolute; top: 50%; width: 24px; height: 24px; border-radius: 50%;
       background: {BLUE}; border: 4px solid #fff; box-shadow: 0 1px 4px rgba(15,27,45,0.35);
       transform: translate(-50%, -50%);}}
.rc-in {{position: relative;}}
.rc-quote, .rc-end {{position: absolute; transform: translateX(-50%); display: flex;
       flex-direction: column; align-items: center; white-space: nowrap; line-height: 1.2;}}
.rc-quote {{bottom: 24px;}}
.rc-end {{top: 24px;}}
.rc-quote span, .rc-end span {{font-size: 0.72rem; color: {INK_2}; text-transform: uppercase;
       letter-spacing: 0.5px;}}
.rc-quote b {{font-size: 1.15rem; color: {BLUE};}}
.rc-end b {{font-size: 1.0rem; color: {NAVY};}}
.footer {{color: {INK_2}; font-size: 0.82rem; text-align: center; margin-top: 2rem;}}
</style>
"""


# ------------------------------------------------------------------ data
@st.cache_resource(show_spinner="Loading the model (on a fresh server the first start downloads it: about 1 minute) ...")
def get_service() -> QuoteService:
    return QuoteService(load_config())             # loaded once per server, shared by sessions


@st.cache_data(show_spinner=False)
def test_results() -> dict:
    cfg = load_config()
    tables = get_path(cfg, "tables")
    guard = json.loads((get_path(cfg, "models") / cfg["evaluation"]["guard_file"]).read_text(encoding="utf-8"))
    return {"guard": guard,
            "metrics": pd.read_csv(tables / "stage_08_test_metrics.csv").set_index("role"),
            "segments": pd.read_csv(tables / "stage_08_error_by_segment.csv", dtype={"value": str}),
            "shap": pd.read_csv(tables / "stage_08_feature_importance_shap.csv"),
            "monitoring": pd.read_csv(tables / "stage_10_monitoring_checks.csv")}


@st.cache_data(show_spinner=False, max_entries=64)
def price_grid(plat: float, plon: float, dlat: float, dlon: float, day: date, group: str) -> pd.DataFrame:
    """Quote and range for this trip at every hour of the 7 days of the chosen week (one batch)."""
    svc = get_service()
    monday = day - timedelta(days=day.weekday())
    times = [datetime.combine(monday + timedelta(days=d), time(h, 0)) for d in range(7) for h in range(24)]
    trips = pd.DataFrame({"tpep_pickup_datetime": times, "pickup_latitude": plat, "pickup_longitude": plon,
                          "dropoff_latitude": dlat, "dropoff_longitude": dlon})
    fare = svc.predict_raw(trips)
    r = svc.ranges[group]
    return pd.DataFrame({"date": [t.date() for t in times], "day": [DAYS[t.weekday()] for t in times],
                         "hour": [t.hour for t in times], "fare": fare.round(2),
                         "low": np.maximum(fare + r["low_offset"], 0).round(2),
                         "high": (fare + r["high_offset"]).round(2)})


# ------------------------------------------------------------------ widgets
def place_input(label: str, default: str) -> tuple[float, float]:
    choice = st.selectbox(label, list(PLACES) + [CUSTOM], index=list(PLACES).index(default),
                          key=f"{label}_place")
    lat0, lon0 = PLACES.get(choice, PLACES[default])
    if choice != CUSTOM:
        return lat0, lon0
    c1, c2 = st.columns(2)
    lat = c1.number_input("Latitude", value=lat0, format="%.4f", key=f"{label}_lat")
    lon = c2.number_input("Longitude", value=lon0, format="%.4f", key=f"{label}_lon")
    return lat, lon


def hero() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="hero"><h1>🚕 NYC Taxi Upfront Fare</h1>'
        "<p>Know the price before the ride - a LightGBM model trained on 2015-2016 New York "
        "yellow-taxi trips, tested once on 11.8 million unseen trips.</p>"
        '<div class="chips"><span class="chip">🎯 89.5% within ±$2.50</span>'
        '<span class="chip">📉 MAE $1.19</span><span class="chip">🚀 43% better than baseline</span>'
        '<span class="chip">⚡ ~29 ms per quote</span><span class="chip">✅ 7/7 targets met</span></div></div>',
        unsafe_allow_html=True)


def trip_map(plat: float, plon: float, dlat: float, dlon: float) -> pdk.Deck:
    points = pd.DataFrame([{"name": "Pickup", "lat": plat, "lon": plon, "color": [37, 125, 224]},
                           {"name": "Dropoff", "lat": dlat, "lon": dlon, "color": [244, 114, 48]}])
    arc = pd.DataFrame([{"from": [plon, plat], "to": [dlon, dlat]}])
    span = max(abs(plat - dlat), abs(plon - dlon), 0.01)
    zoom = 13 if span < 0.03 else 12 if span < 0.07 else 11 if span < 0.15 else 10 if span < 0.3 else 9
    return pdk.Deck(
        layers=[pdk.Layer("ArcLayer", arc, get_source_position="from", get_target_position="to",
                          get_source_color=[37, 125, 224], get_target_color=[244, 114, 48], get_width=5,
                          get_height=0.35),
                pdk.Layer("ScatterplotLayer", points, get_position=["lon", "lat"], get_fill_color="color",
                          get_radius=140, radius_min_pixels=8, stroked=True, get_line_color=[255, 255, 255],
                          line_width_min_pixels=2, pickable=True)],
        initial_view_state=pdk.ViewState(latitude=(plat + dlat) / 2, longitude=(plon + dlon) / 2,
                                         zoom=zoom, pitch=40),
        tooltip={"text": "{name}"}, map_style=None)


# ------------------------------------------------------------------ charts
def _style(chart: alt.Chart, height: int) -> alt.Chart:
    return (chart.properties(height=height)
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=INK_2, titleColor=INK_2, gridColor=GRID, domainColor=GRID,
                            labelFontSize=12, titleFontSize=12, titleFontWeight="normal")
            .configure_legend(labelColor=INK, titleColor=INK_2, orient="top"))


def range_card(fare: float, low: float, high: float) -> str:
    """Price range as an HTML card: a bar zoomed to the range, the quote as a marker on it,
    the quote label above and the low / high labels below (they can never overlap)."""
    pad = max((high - low) * 0.30, 0.5)
    lo, hi = max(low - pad, 0.0), high + pad

    def pos(v: float) -> float:
        return (v - lo) / (hi - lo) * 100

    a, b, f = pos(low), pos(high), pos(fare)

    def gap(v: float) -> str:
        return f"{'−' if v < 0 else '+'}&#36;{abs(v):,.2f}"

    return f"""
<div class="rc"><div class="rc-in">
  <div class="rc-quote" style="left:{f:.1f}%"><span>Quote</span><b>&#36;{fare:,.2f}</b></div>
  <div class="rc-track">
    <div class="rc-band" style="left:{a:.1f}%; width:{b - a:.1f}%"></div>
    <div class="rc-dot" style="left:{f:.1f}%"></div>
  </div>
  <div class="rc-end" style="left:{a:.1f}%"><b>&#36;{low:,.2f}</b><span>low · {gap(low - fare)}</span></div>
  <div class="rc-end" style="left:{b:.1f}%"><b>&#36;{high:,.2f}</b><span>high · {gap(high - fare)}</span></div>
</div></div>"""


def fare_by_hour(day_df: pd.DataFrame, hour: int) -> alt.Chart:
    base = alt.Chart(day_df).encode(x=alt.X("hour:O", title="Pickup hour", axis=alt.Axis(labelAngle=0)))
    band = base.mark_area(color=ORANGE, opacity=0.18).encode(
        y=alt.Y("low:Q", title="USD", scale=alt.Scale(zero=False)), y2="high:Q")
    line = base.mark_line(color=BLUE, strokeWidth=3, point=alt.OverlayMarkDef(color=BLUE, size=40)).encode(
        y="fare:Q", tooltip=[alt.Tooltip("hour:O", title="Hour"), alt.Tooltip("fare:Q", title="Quote", format="$.2f"),
                             alt.Tooltip("low:Q", title="Low", format="$.2f"),
                             alt.Tooltip("high:Q", title="High", format="$.2f")])
    pick = alt.Chart(day_df[day_df.hour == hour]).mark_point(
        filled=True, size=260, color=ORANGE, stroke="white", strokeWidth=2).encode(x="hour:O", y="fare:Q")
    return _style(alt.layer(band, line, pick), 340)


def week_heatmap(grid: pd.DataFrame, day: date, hour: int) -> alt.Chart:
    heat = alt.Chart(grid).mark_rect(cornerRadius=3, stroke="white", strokeWidth=1).encode(
        x=alt.X("hour:O", title="Pickup hour", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("day:N", sort=DAYS, title=None),
        color=alt.Color("fare:Q", title="Quote (USD)", scale=alt.Scale(range=["#e3effc", "#7fb0ec", BLUE, "#0f3f80"])),
        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("date:T", title="Date", format="%b %d"),
                 alt.Tooltip("hour:O", title="Hour"), alt.Tooltip("fare:Q", title="Quote", format="$.2f")])
    pick = alt.Chart(grid[(grid.date == day) & (grid.hour == hour)]).mark_rect(
        fill=None, stroke=ORANGE, strokeWidth=3).encode(x="hour:O", y=alt.Y("day:N", sort=DAYS))
    return _style(alt.layer(heat, pick), 270)


def group_accuracy(seg: pd.DataFrame) -> alt.Chart:
    a = seg[seg.segment == "airport"].assign(value=lambda d: d.value.replace(
        {"none": "No airport", "LGA": "LaGuardia", "EWR": "Newark"}))
    long = pd.concat([pd.DataFrame({"group": a.value, "model": "LightGBM (selected)", "rate": a.within_band_selected}),
                      pd.DataFrame({"group": a.value, "model": "Baseline", "rate": a.within_band_baseline})])
    bars = alt.Chart(long).mark_bar(cornerRadiusEnd=4, height=14).encode(
        y=alt.Y("group:N", title=None, sort=["No airport", "JFK", "LaGuardia", "Newark"]),
        yOffset=alt.YOffset("model:N", sort=["LightGBM (selected)", "Baseline"]),
        x=alt.X("rate:Q", title="Quotes within ±$2.50", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("model:N", title=None, scale=alt.Scale(domain=["LightGBM (selected)", "Baseline"],
                                                                range=[BLUE, ORANGE])),
        tooltip=[alt.Tooltip("group:N", title="Group"), alt.Tooltip("model:N", title="Model"),
                 alt.Tooltip("rate:Q", title="Within ±$2.50", format=".1%")])
    target = alt.Chart(pd.DataFrame({"x": [0.8]})).mark_rule(color=INK, strokeDash=[5, 4]).encode(x="x:Q")
    return _style(alt.layer(bars, target), 300)


def shap_drivers(shap: pd.DataFrame) -> alt.Chart:
    names = {"haversine_miles": "Distance", "hour": "Hour", "day_of_week": "Day of week",
             "is_weekend": "Weekend", "pickup_latitude": "Pickup latitude", "pickup_longitude": "Pickup longitude",
             "dropoff_latitude": "Dropoff latitude", "dropoff_longitude": "Dropoff longitude"}
    s = shap.head(8).assign(name=lambda d: d.feature.map(names).fillna(d.feature))
    return _style(alt.Chart(s).mark_bar(cornerRadiusEnd=4, color=VIOLET).encode(
        y=alt.Y("name:N", sort="-x", title=None),
        x=alt.X("mean_abs_contribution_usd:Q", title="Average effect on a quote (USD, SHAP)"),
        tooltip=[alt.Tooltip("name:N", title="Feature"),
                 alt.Tooltip("mean_abs_contribution_usd:Q", title="Average effect", format="$.2f")]), 300)


# ------------------------------------------------------------------ page
def main() -> None:
    st.set_page_config(page_title="NYC Taxi Upfront Fare", page_icon="🚕", layout="wide")
    hero()
    svc = get_service()

    with st.sidebar:
        st.markdown("## 🗺️ Plan a trip")
        plat, plon = place_input("Pickup", "Times Square")
        dlat, dlon = place_input("Dropoff", "JFK Airport")
        day = st.date_input("Pickup date", value=date(2016, 3, 15))
        hour_time = st.time_input("Pickup time", value=time(17, 30), step=1800)
        st.markdown("---")
        st.markdown('<p class="small">The model learned 2015-2016 fares; today\'s fares are higher. '
                    "Tolls and tips are not included.</p>", unsafe_allow_html=True)
        st.markdown(f"[⭐ Source code on GitHub]({REPO_URL})")

    q = svc.quote(plat, plon, dlat, dlon, datetime.combine(day, hour_time))
    quoted = q.fare is not None

    if q.status == "ok":
        st.success(f"✅ Quote ready - {GROUP_NAMES.get(q.group, q.group)}, about 80% of real fares "
                   "fall inside the price range.")
    elif q.status == "wide_range":
        st.warning("⚠️ " + " ".join(q.messages))
    else:
        st.error(("🚫 " if q.status == "refused" else "✋ ") + " ".join(q.messages))

    if quoted:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Upfront fare", f"${q.fare:,.2f}")
        c2.metric("Price range", f"${math.floor(q.low)} - ${math.ceil(q.high)}")   # rounded outward
        c3.metric("Straight-line distance", f"{q.straight_miles:.2f} mi")
        c4.metric("Quote time", f"{q.latency_ms:.0f} ms")

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.pydeck_chart(trip_map(plat, plon, dlat, dlon), height=380)
        st.caption("🔵 Pickup → 🟠 dropoff. The arc shows the straight-line distance, not the driving route.")
    with right:
        st.markdown("#### 💲 Price range")
        if quoted:
            st.markdown(range_card(q.fare, q.low, q.high), unsafe_allow_html=True)
            st.markdown(f'<p class="small">The meter fare should land between <b>${q.low:,.2f}</b> and '
                        f"<b>${q.high:,.2f}</b> for about 8 in 10 trips like this one.</p>",
                        unsafe_allow_html=True)
        else:
            st.markdown('<p class="small">No quote for this trip, so no price range.</p>', unsafe_allow_html=True)
        st.markdown("#### 🧾 Trip details")
        st.dataframe(pd.DataFrame({
            "": ["Status", "Trip group", "Pickup", "Model"],
            "Value": [q.status, GROUP_NAMES.get(q.group, q.group or "-"),
                      f"{DAYS[day.weekday()]} {day:%d %b %Y}, {hour_time:%H:%M}", q.model or "-"]}),
            hide_index=True, width="stretch")

    t_hour, t_week, t_perf, t_how = st.tabs(["🕐 Fare by hour", "📅 Week × hour", "📊 Model performance",
                                             "ℹ️ How it works"])
    grid = price_grid(plat, plon, dlat, dlon, day, q.group) if quoted else None

    with t_hour:
        if grid is None:
            st.markdown("No quote for this trip - pick another pickup or dropoff.")
        else:
            d = grid[grid.date == day]
            cheap, dear = d.loc[d.fare.idxmin()], d.loc[d.fare.idxmax()]
            st.markdown(f"#### The same trip costs **${cheap.fare:,.2f}** at {int(cheap.hour):02d}:00 "
                        f"and **${dear.fare:,.2f}** at {int(dear.hour):02d}:00 on {DAYS[day.weekday()]} {day:%d %b}")
            st.altair_chart(fare_by_hour(d, hour_time.hour), width="stretch")
            st.caption("🔵 Quote · 🟠 shaded band = price range · 🟠 dot = your pickup hour. Traffic makes "
                       "daytime trips cost more per mile.")
    with t_week:
        if grid is None:
            st.markdown("No quote for this trip - pick another pickup or dropoff.")
        else:
            st.markdown(f"#### Quote for this trip at every hour of the week of {grid.date.min():%d %b %Y}")
            st.altair_chart(week_heatmap(grid, day, hour_time.hour), width="stretch")
            st.caption("Darker = more expensive. 🟠 outline = your pickup time. Hover a cell for the price.")
    with t_perf:
        res = test_results()
        m, g = res["metrics"], res["guard"]
        st.markdown(f"#### Tested once on an unseen month: March 2016, {g['rows']:,} trips")
        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Within ±$2.50", f"{m.loc['selected', 'within_band_rate']:.1%}",
                  f"{(m.loc['selected', 'within_band_rate'] - m.loc['baseline', 'within_band_rate']) * 100:+.1f} pts vs baseline")
        p2.metric("Mean absolute error", f"${m.loc['selected', 'mae']:.2f}",
                  f"{-m.loc['selected', 'gain_over_baseline']:.0%} vs baseline", delta_color="inverse")
        p3.metric("R²", f"{m.loc['selected', 'r2']:.3f}")
        p4.metric("Targets met", f"{g['targets_met']} / 7")
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("##### 🎯 Accuracy by trip group")
            st.altair_chart(group_accuracy(res["segments"]), width="stretch")
            st.caption("Dashed line = 80% target. Airport trips to LaGuardia and Newark are harder - "
                       "the app gives them a wider price range.")
        with b:
            st.markdown("##### 🧠 What drives a quote")
            st.altair_chart(shap_drivers(res["shap"]), width="stretch")
            st.caption("Average effect of each feature on a quote (SHAP values): distance first, then "
                       "time and place.")
        mon = res["monitoring"]
        ok = int((mon.level == "ok").sum())
        st.markdown(f"##### 📡 Monitoring: {mon.month.iloc[0]} vs {mon.reference_month.iloc[0]} - "
                    f"**{ok} of {len(mon)} checks OK**")
    with t_how:
        rules = svc.dep["rules"]
        st.markdown(f"""
#### How a quote is made
1. **Check the input** - coordinates must be numbers inside New York City.
2. **Build 14 features** with the *same SQL as training*: distance, hour, day, location, 6 airport flags.
3. **Apply the rules** - same place or more than {rules['max_straight_miles']:g} miles in a straight line: no quote.
4. **Predict** with LightGBM (Huber loss, 10,000 trees) and add the **price range** of the trip group,
   measured on a validation week (10th-90th percentile of the errors).
5. **Warn honestly** - LaGuardia and Newark trips get a wider range and a message.

| Status | Meaning |
|---|---|
| ✅ `ok` | Normal quote with a price range |
| ⚠️ `wide_range` | LaGuardia or Newark trip: wider range |
| ✋ `no_quote` | Same place, or over {rules['max_straight_miles']:g} miles |
| 🚫 `refused` | Outside New York City |

The full pipeline - 47 million trips, data cleaning, model, tests and monitoring - is on
[GitHub]({REPO_URL}).
""")
    st.markdown(f'<div class="footer">Built by Shaik Basha · <a href="{REPO_URL}">GitHub</a> · '
                "Data: NYC Taxi &amp; Limousine Commission (public) · Portfolio project, not a booking service</div>",
                unsafe_allow_html=True)


main()
