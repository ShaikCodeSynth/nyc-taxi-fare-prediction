"""Build tiny in-memory 'trips' tables for unit tests (no real data needed)."""
from __future__ import annotations

from datetime import datetime

import duckdb
import pandas as pd

GOOD_TRIP = {
    "VendorID": 2,
    "tpep_pickup_datetime": datetime(2016, 1, 15, 10, 0, 0),
    "tpep_dropoff_datetime": datetime(2016, 1, 15, 10, 15, 0),     # 15 minutes
    "passenger_count": 1,
    "trip_distance": 2.5,
    "pickup_longitude": -73.98, "pickup_latitude": 40.75,          # Midtown
    "RatecodeID": 1, "store_and_fwd_flag": "N",
    "dropoff_longitude": -73.96, "dropoff_latitude": 40.77,
    "payment_type": 1,
    "fare_amount": 12.0, "extra": 0.0, "mta_tax": 0.5, "tip_amount": 2.0,
    "tolls_amount": 0.0, "improvement_surcharge": 0.3, "total_amount": 14.8,
    "source_file": "yellow_tripdata_2016-01.csv",
}


def trip(**changes) -> dict:
    """A copy of GOOD_TRIP with some fields changed."""
    return {**GOOD_TRIP, **changes}


def make_trips_view(con: duckdb.DuckDBPyConnection, trips: list[dict]) -> None:
    """Create the view 'trips' (same name the real code uses) from a list of dicts."""
    con.register("trips_df", pd.DataFrame(trips))
    con.execute("CREATE OR REPLACE VIEW trips AS SELECT * FROM trips_df")
