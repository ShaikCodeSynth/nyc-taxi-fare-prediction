"""Fare quote service (Stage 09): one trip in, one upfront quote out.

- The model is loaded ONCE (QuoteService start-up).
- Features are built with the SAME DuckDB SQL as training (feature_select_list), so the
  service cannot compute a feature differently from the data the model learned on.
- "Go with limits" (Stage 08): outside the NYC box -> refused; straight line > 20 miles or
  pickup = dropoff -> no automatic quote; Newark / LaGuardia -> wider range and a warning.
- The price range comes from validation-week errors per group (models/quote_ranges.json).
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import duckdb
import numpy as np
import pandas as pd

from nyc_taxi_fare.config import get_path
from nyc_taxi_fare.features.build_features import feature_columns, feature_select_list

RAW = ["tpep_pickup_datetime", "pickup_latitude", "pickup_longitude",
       "dropoff_latitude", "dropoff_longitude"]
STATUS_OK, STATUS_WIDE, STATUS_NO_QUOTE, STATUS_REFUSED = "ok", "wide_range", "no_quote", "refused"


@dataclass
class Quote:
    status: str                         # ok | wide_range | no_quote | refused
    fare: float | None = None           # quoted fare (USD), rounded to cents
    low: float | None = None            # price range shown to the customer
    high: float | None = None
    group: str | None = None            # normal | LGA | EWR
    straight_miles: float | None = None
    messages: list[str] = field(default_factory=list)
    model: str | None = None
    latency_ms: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def trip_group(features: pd.DataFrame) -> pd.Series:
    """'EWR', 'LGA' or 'normal' from the airport flags (EWR first: the widest range)."""
    ewr = (features["pickup_ewr"] == 1) | (features["dropoff_ewr"] == 1)
    lga = (features["pickup_lga"] == 1) | (features["dropoff_lga"] == 1)
    return pd.Series(np.select([ewr, lga], ["EWR", "LGA"], "normal"), index=features.index)


def load_ranges(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["groups"]


class QuoteService:
    """Thread-safe quote service. predict/ranges can be injected for tests."""

    def __init__(self, cfg: dict, predict: Callable[[pd.DataFrame], np.ndarray] | None = None,
                 ranges: dict | None = None, model_name: str | None = None):
        self.cfg = cfg
        self.dep = cfg["deployment"]
        self.bounds = cfg["data_quality"]["nyc_bounds"]
        self.features = feature_columns(cfg["features"])
        self._select = ", ".join(feature_select_list(cfg["features"], cfg["eda"]["airports"]))
        if predict is None:
            from nyc_taxi_fare.evaluation.scoring import load_models    # loads the 235 MB model
            from nyc_taxi_fare.serving.model_store import ensure_model
            ensure_model(cfg)                          # fresh machine: fetch it from the release
            model_name, predict = load_models(cfg)["selected"]
        self.predict = predict
        self.model_name = model_name
        self.ranges = ranges if ranges is not None else load_ranges(
            get_path(cfg, "models") / self.dep["ranges_file"])
        self._con = duckdb.connect()
        self._lock = threading.Lock()

    # ------------------------------------------------------------ features
    def build_features(self, trips: pd.DataFrame) -> pd.DataFrame:
        """The 14 model features for raw trips (columns RAW), with the training SQL and types."""
        missing = [c for c in RAW if c not in trips.columns]
        if missing:
            raise ValueError(f"missing trip fields: {missing}")
        with self._lock:
            self._con.register("req", trips[RAW])
            try:
                df = self._con.execute(f"SELECT {self._select} FROM req").df()
            finally:
                self._con.unregister("req")
        for c in df.columns:                                    # same types as modeling.data
            df[c] = df[c].astype(np.float32 if df[c].dtype.kind == "f" else np.int8)
        return df[self.features]

    def predict_raw(self, trips: pd.DataFrame) -> np.ndarray:
        """Model output for many trips, no rules (used by the parity test)."""
        return np.asarray(self.predict(self.build_features(trips)), dtype=np.float64)

    # ------------------------------------------------------------ one quote
    def _inside(self, lat: float, lon: float) -> bool:
        b = self.bounds
        return b["lat_min"] <= lat <= b["lat_max"] and b["lon_min"] <= lon <= b["lon_max"]

    def quote(self, pickup_lat: float, pickup_lon: float, dropoff_lat: float,
              dropoff_lon: float, pickup_time: datetime | str) -> Quote:
        start = time.perf_counter()
        q = self._quote(pickup_lat, pickup_lon, dropoff_lat, dropoff_lon, pickup_time)
        q.model = self.model_name
        q.latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return q

    def _quote(self, plat, plon, dlat, dlon, when) -> Quote:
        try:
            coords = [float(v) for v in (plat, plon, dlat, dlon)]
            ts = pd.Timestamp(when)
            if pd.isna(ts):
                raise ValueError
        except (TypeError, ValueError):
            return Quote(STATUS_REFUSED, messages=["Invalid input: coordinates must be numbers "
                                                   "and the pickup time a valid date and time."])
        if any(np.isnan(coords)):
            return Quote(STATUS_REFUSED, messages=["Invalid input: a coordinate is missing."])
        plat, plon, dlat, dlon = coords
        outside = [name for name, (la, lo) in (("pickup", (plat, plon)), ("dropoff", (dlat, dlon)))
                   if not self._inside(la, lo)]
        if outside:
            return Quote(STATUS_REFUSED, messages=[
                f"The {' and '.join(outside)} point is outside the New York City service area."])

        trip = pd.DataFrame([{"tpep_pickup_datetime": ts.to_pydatetime().replace(tzinfo=None),
                              "pickup_latitude": plat, "pickup_longitude": plon,
                              "dropoff_latitude": dlat, "dropoff_longitude": dlon}])
        feats = self.build_features(trip)
        miles = float(feats["haversine_miles"].iloc[0])
        group = str(trip_group(feats).iloc[0])
        rules = self.dep["rules"]
        if miles < rules["min_straight_miles"]:
            return Quote(STATUS_NO_QUOTE, group=group, straight_miles=round(miles, 2),
                         messages=["Pickup and dropoff are the same place - no quote."])
        if miles > rules["max_straight_miles"]:
            return Quote(STATUS_NO_QUOTE, group=group, straight_miles=round(miles, 2), messages=[
                f"Trips over {rules['max_straight_miles']:g} miles in a straight line get a price "
                "on request (the model is not reliable there)."])

        fare = float(self.predict(feats)[0])
        r = self.ranges[group]
        low, high = max(fare + r["low_offset"], 0.0), fare + r["high_offset"]
        if group in rules["wide_range_groups"]:
            name = {"EWR": "Newark Airport", "LGA": "LaGuardia Airport"}[group]
            return Quote(STATUS_WIDE, round(fare, 2), round(low, 2), round(high, 2), group,
                         round(miles, 2), [f"{name} trip: the final fare varies more, so the "
                                           "price range is wider."])
        return Quote(STATUS_OK, round(fare, 2), round(low, 2), round(high, 2), group, round(miles, 2))
