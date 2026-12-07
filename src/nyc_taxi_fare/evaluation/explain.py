"""Explainability for the LightGBM model (Stage 08).

- gain_importance(): how much each feature reduced the training loss, over all trees.
- contributions(): per-trip SHAP values from LightGBM itself (pred_contrib=True):
  prediction = base value + sum of the 14 feature contributions, in USD. The mean
  absolute contribution says how many dollars a feature moves a typical quote.
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd


def gain_importance(booster: lgb.Booster) -> pd.DataFrame:
    """Gain and split counts per feature, largest gain first."""
    df = pd.DataFrame({"feature": booster.feature_name(),
                       "gain": booster.feature_importance("gain"),
                       "splits": booster.feature_importance("split")})
    df["gain_pct"] = df["gain"] * 100 / df["gain"].sum()
    return df.sort_values("gain", ascending=False, ignore_index=True)


def contributions(booster: lgb.Booster, x: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, float]:
    """(summary per feature, contribution matrix n x 14, base value in USD).

    Raises if the contributions do not add up to the model's predictions.
    """
    raw = booster.predict(x, pred_contrib=True)
    contrib, base = raw[:, :-1], raw[:, -1]
    pred = booster.predict(x)
    if not np.allclose(contrib.sum(axis=1) + base, pred, atol=1e-6):
        raise RuntimeError("SHAP contributions do not add up to the predictions")
    summary = pd.DataFrame({"feature": list(x.columns),
                            "mean_abs_contribution_usd": np.abs(contrib).mean(axis=0),
                            "mean_contribution_usd": contrib.mean(axis=0)})
    summary = summary.sort_values("mean_abs_contribution_usd", ascending=False, ignore_index=True)
    return summary, contrib, float(base[0])


def half_sample_stability(contrib: np.ndarray, features: list[str]) -> pd.DataFrame:
    """Mean |contribution| on the first and second half of the sample, per feature.

    If the two halves give nearly the same values and order, the sample is big enough.
    """
    half = len(contrib) // 2
    a, b = np.abs(contrib[:half]).mean(axis=0), np.abs(contrib[half:]).mean(axis=0)
    df = pd.DataFrame({"feature": features, "half_a_usd": a, "half_b_usd": b})
    df["rank_a"] = df["half_a_usd"].rank(ascending=False).astype(int)
    df["rank_b"] = df["half_b_usd"].rank(ascending=False).astype(int)
    df["diff_usd"] = (df["half_a_usd"] - df["half_b_usd"]).abs()
    return df.sort_values("half_a_usd", ascending=False, ignore_index=True)
