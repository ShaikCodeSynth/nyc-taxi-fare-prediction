"""Fare quote demo app (Stage 09).

Pick a pickup and a dropoff (named places or your own coordinates) and a pickup time;
the app shows the upfront fare, its price range, the trip group, any warnings and a map.
It calls the same QuoteService as the API, so the numbers are identical.

Run from the project root (ds_env activated):
    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import sys
from datetime import date, datetime, time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd  # noqa: E402
import pydeck as pdk  # noqa: E402
import streamlit as st  # noqa: E402

from nyc_taxi_fare.config import load_config  # noqa: E402
from nyc_taxi_fare.serving.quote import QuoteService  # noqa: E402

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
BLUE, ORANGE = [37, 125, 224], [244, 114, 48]       # #257de0 pickup, #f47230 dropoff
STATUS_TEXT = {"ok": "Quote", "wide_range": "Quote - wider price range",
               "no_quote": "No quote", "refused": "Refused"}


@st.cache_resource(show_spinner="Loading the model (on a fresh server the first start downloads it: about 1 minute) ...")
def get_service() -> QuoteService:
    return QuoteService(load_config())             # loaded once per server, shared by sessions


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


def trip_map(plat: float, plon: float, dlat: float, dlon: float) -> pdk.Deck:
    points = pd.DataFrame([{"name": "Pickup", "lat": plat, "lon": plon, "color": BLUE},
                           {"name": "Dropoff", "lat": dlat, "lon": dlon, "color": ORANGE}])
    line = pd.DataFrame([{"from": [plon, plat], "to": [dlon, dlat]}])
    span = max(abs(plat - dlat), abs(plon - dlon), 0.01)
    zoom = 13 if span < 0.03 else 12 if span < 0.07 else 11 if span < 0.15 else 10 if span < 0.3 else 9
    return pdk.Deck(
        layers=[pdk.Layer("LineLayer", line, get_source_position="from", get_target_position="to",
                          get_color=[120, 120, 120], get_width=2),
                pdk.Layer("ScatterplotLayer", points, get_position=["lon", "lat"], get_fill_color="color",
                          get_radius=120, radius_min_pixels=7, stroked=True, get_line_color=[255, 255, 255],
                          line_width_min_pixels=2, pickable=True)],
        initial_view_state=pdk.ViewState(latitude=(plat + dlat) / 2, longitude=(plon + dlon) / 2, zoom=zoom),
        tooltip={"text": "{name}"}, map_style=None)


def main() -> None:
    st.set_page_config(page_title="NYC Taxi Upfront Fare", layout="wide")
    st.title("NYC Taxi Upfront Fare")
    st.caption("An upfront price before the ride, from a LightGBM model trained on 2015-2016 "
               "New York yellow-taxi trips. Portfolio project - not a real booking service.")
    svc = get_service()

    left, right = st.columns([1, 1.4], gap="large")
    with left:
        st.subheader("Trip")
        plat, plon = place_input("Pickup", "Times Square")
        dlat, dlon = place_input("Dropoff", "JFK Airport")
        c1, c2 = st.columns(2)
        day = c1.date_input("Pickup date", value=date(2016, 3, 15))
        hour = c2.time_input("Pickup time", value=time(17, 30), step=1800)
        q = svc.quote(plat, plon, dlat, dlon, datetime.combine(day, hour))

        st.subheader(STATUS_TEXT.get(q.status, q.status))
        if q.fare is not None:
            st.metric("Upfront fare", f"${q.fare:,.2f}")
            st.write(f"Price range: **${q.low:,.2f} - ${q.high:,.2f}** (trip group: {q.group})")
        for msg in q.messages:
            (st.warning if q.status == "wide_range" else st.error)(msg)
        details = {"Straight-line distance": f"{q.straight_miles} miles" if q.straight_miles is not None else "-",
                   "Model": q.model, "Quote time": f"{q.latency_ms} ms"}
        st.table(pd.DataFrame(details.items(), columns=["", "Value"]).set_index(""))

    with right:
        st.pydeck_chart(trip_map(plat, plon, dlat, dlon), height=480)
        st.caption("Blue = pickup, orange = dropoff. The line is the straight-line distance, "
                   "not the driving route.")

    with st.expander("How the price range works"):
        st.write("The range comes from the model's errors on a validation week (10th to 90th "
                 "percentile per trip group). LaGuardia and Newark trips have more varied fares, "
                 "so their range is wider and the app says so. Trips outside New York City, "
                 f"shorter than {svc.dep['rules']['min_straight_miles']} miles or longer than "
                 f"{svc.dep['rules']['max_straight_miles']:g} miles in a straight line get no quote.")


main()
