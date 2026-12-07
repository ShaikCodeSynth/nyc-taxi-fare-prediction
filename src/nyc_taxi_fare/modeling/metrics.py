"""Model metrics (kpis_and_metrics.md; config.yaml business.kpi_targets / model_targets).

All inputs are converted to float64 first, so float32 data gives exact sums.
error = prediction - actual: positive = over-estimate (customer quoted too much).
"""
from __future__ import annotations

import numpy as np


def regression_metrics(y_true, y_pred, band_usd: float = 2.50,
                       large_error_usd: float = 5.00) -> dict[str, float]:
    """MAE, RMSE, median absolute error, R2 and the three business rates."""
    y = np.asarray(y_true, dtype=np.float64)
    p = np.asarray(y_pred, dtype=np.float64)
    if y.shape != p.shape or y.size == 0:
        raise ValueError(f"need equal, non-empty arrays (got {y.shape} and {p.shape})")
    err = p - y
    abs_err = np.abs(err)
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return {
        "rows": int(y.size),
        "mae": float(abs_err.mean()),
        "rmse": float(np.sqrt(ss_res / y.size)),
        "median_ae": float(np.median(abs_err)),
        "r2": 1 - ss_res / ss_tot if ss_tot else float("nan"),
        "within_band_rate": float(np.mean(abs_err <= band_usd)),
        "large_over_estimate_rate": float(np.mean(err > large_error_usd)),
        "large_under_estimate_rate": float(np.mean(err < -large_error_usd)),
    }


def check_targets(m: dict[str, float], business: dict) -> dict[str, bool]:
    """Compare metrics with the Stage 01 targets; True = target met."""
    k, t = business["kpi_targets"], business["model_targets"]
    return {
        "mae": m["mae"] <= t["mae_max"],
        "rmse": m["rmse"] <= t["rmse_max"],
        "median_ae": m["median_ae"] <= t["median_ae_max"],
        "r2": m["r2"] >= t["r2_min"],
        "within_band_rate": m["within_band_rate"] >= k["accuracy_rate_min"],
        "large_over_estimate_rate": m["large_over_estimate_rate"] <= k["large_over_estimate_rate_max"],
        "large_under_estimate_rate": m["large_under_estimate_rate"] <= k["large_under_estimate_rate_max"],
    }
