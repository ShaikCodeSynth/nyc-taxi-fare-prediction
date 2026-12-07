"""Baseline model (decision D-1): fare = intercept + slope x haversine_miles.

Fitted by ordinary least squares in closed form (no iterations, no library):
    slope = cov(x, y) / var(x),  intercept = mean(y) - slope * mean(x)
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class LinearBaseline:
    feature: str
    intercept: float = 0.0
    slope: float = 0.0
    rows_fitted: int = 0

    def fit(self, x: pd.DataFrame, y) -> "LinearBaseline":
        xv = np.asarray(x[self.feature], dtype=np.float64)
        yv = np.asarray(y, dtype=np.float64)
        x_mean, y_mean = xv.mean(), yv.mean()
        var = np.mean((xv - x_mean) ** 2)
        if var == 0:
            raise ValueError(f"{self.feature} has no variance - cannot fit a line")
        self.slope = float(np.mean((xv - x_mean) * (yv - y_mean)) / var)
        self.intercept = float(y_mean - self.slope * x_mean)
        self.rows_fitted = int(xv.size)
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        return self.intercept + self.slope * np.asarray(x[self.feature], dtype=np.float64)

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "LinearBaseline":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))
