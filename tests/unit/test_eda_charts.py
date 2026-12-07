"""Smoke tests: every chart function writes a PNG from tiny tables (no real data needed)."""
import numpy as np
import pandas as pd

from nyc_taxi_fare.analysis import eda_charts as charts
from nyc_taxi_fare.config import load_config

CFG = load_config()
RNG = np.random.default_rng(0)
SAMPLE = pd.DataFrame({
    "fare_amount": RNG.uniform(3, 60, 500), "trip_distance": RNG.uniform(0.2, 20, 500),
    "pickup_longitude": RNG.uniform(-74.02, -73.93, 500),
    "pickup_latitude": RNG.uniform(40.70, 40.80, 500),
})
TIME = pd.DataFrame([{"weekday": d, "hour": h, "trips": 10, "fare_median": 9.0,
                      "fare_per_mile_median": 5.0, "speed_mph_median": 10.0}
                     for d in range(1, 8) for h in range(24)])
AIRPORTS = pd.DataFrame([{"direction": d, "airport": a, "trips": 10, "fare_median": 30.0}
                         for d in ("pickup", "dropoff") for a in ("JFK", "LGA", "EWR", "none")])
PASSENGERS = pd.DataFrame({"passenger_count": range(1, 7), "trips_pct": [50, 20, 10, 10, 5, 5],
                           "fare_per_mile_median": [5.0] * 6})
BY_HOUR = pd.DataFrame({"hour": range(24), "quarantine_pct": 3.0, "gps_removed_pct": 1.8})
BY_VENDOR = pd.DataFrame({"vendor": [1, 2], "quarantine_pct": [4.0, 2.0],
                          "gps_removed_pct": [2.6, 1.0]})


def test_every_chart_writes_a_png(tmp_path):
    made = [
        charts.fare_distribution(SAMPLE, 9.0, tmp_path / "01.png"),
        charts.fare_vs_distance(SAMPLE, 2.7, 4.5, 0.97, tmp_path / "02.png"),
        charts.fare_per_mile_by_hour(TIME, tmp_path / "03.png"),
        charts.trips_and_fare_by_weekday(TIME, tmp_path / "04.png"),
        charts.airport_fares(AIRPORTS, tmp_path / "05.png"),
        charts.fare_by_passenger_count(PASSENGERS, tmp_path / "06.png"),
        charts.drift_2015_vs_2016({"2015-01": SAMPLE, "2016-01": SAMPLE}, tmp_path / "07.png"),
        charts.quarantine_share_by_hour(BY_HOUR, BY_VENDOR, tmp_path / "08.png"),
        charts.pickup_density_map(SAMPLE, CFG["eda"]["airports"],
                                  CFG["data_quality"]["nyc_bounds"], tmp_path / "09.png"),
    ]
    for p in made:
        assert p.exists() and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_palette_uses_only_the_first_three_reference_slots():
    assert (charts.BLUE, charts.ORANGE, charts.AQUA) == ("#257de0", "#f47230", "#00b894")
