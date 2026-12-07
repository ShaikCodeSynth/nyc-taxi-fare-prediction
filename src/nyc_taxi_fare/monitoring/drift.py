"""Monitoring checks for a new month against the reference month (config.yaml, monitoring).

Every check returns a row: check, scope, value, reference, limit, level (ok / warning / alert).
Input checks (PSI) need only the trips; accuracy and range checks need the meter fares.
error = prediction - actual (same sign as modeling.metrics).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from nyc_taxi_fare.modeling.metrics import regression_metrics

OK, WARNING, ALERT = "ok", "warning", "alert"
LEVEL_ORDER = {OK: 0, WARNING: 1, ALERT: 2}
MONITOR_GROUPS = ["normal", "JFK", "LGA", "EWR"]


def classify(value: float, warning: float | None = None, alert: float | None = None,
             higher_is_worse: bool = True) -> str:
    """ok / warning / alert. A value exactly at a limit is still within it."""
    def beyond(limit):
        return limit is not None and (value > limit if higher_is_worse else value < limit)
    return ALERT if beyond(alert) else WARNING if beyond(warning) else OK


def check(name: str, scope: str, value: float, reference: float | None, limit: str, level: str) -> dict:
    return {"check": name, "scope": scope, "value": value, "reference": reference,
            "limit": limit, "level": level}


def monitor_group(features: pd.DataFrame) -> pd.Series:
    """'EWR', 'LGA', 'JFK' or 'normal' from the airport flags (same order as the quote ranges)."""
    def any_flag(code):
        return (features[f"pickup_{code}"] == 1) | (features[f"dropoff_{code}"] == 1)
    return pd.Series(np.select([any_flag("ewr"), any_flag("lga"), any_flag("jfk")], ["EWR", "LGA", "JFK"],
                               "normal"), index=features.index)


def range_group(features: pd.DataFrame) -> pd.Series:
    """The quote-range group: JFK trips use the normal range (serving.quote.trip_group)."""
    return monitor_group(features).replace("JFK", "normal")


# ------------------------------------------------------------------ input drift
def quantile_edges(reference, bins: int) -> np.ndarray:
    """Inner bin edges at the reference quantiles (duplicates removed)."""
    ref = np.asarray(reference, dtype=np.float64)
    return np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)[1:-1]))


def shares(values, edges: np.ndarray | None = None, categories=None) -> pd.Series:
    """Share of rows per bin (edges) or per category."""
    if edges is not None:
        idx = np.searchsorted(edges, np.asarray(values, dtype=np.float64), side="right")
        counts = np.bincount(idx, minlength=len(edges) + 1)
        return pd.Series(counts / max(counts.sum(), 1))
    s = pd.Series(values).value_counts(normalize=True)
    return s.reindex(categories, fill_value=0.0) if categories is not None else s


def psi(reference: pd.Series, current: pd.Series, epsilon: float = 1e-4) -> float:
    """Population stability index of two share vectors over the same bins."""
    r = np.clip(np.asarray(reference, dtype=np.float64), epsilon, None)
    c = np.clip(np.asarray(current, dtype=np.float64), epsilon, None)
    return float(np.sum((c - r) * np.log(c / r)))


def feature_psi(ref: pd.Series, cur: pd.Series, spec: dict, epsilon: float) -> float:
    if spec["kind"] == "quantile":
        edges = quantile_edges(ref, spec["bins"])
        return psi(shares(ref, edges), shares(cur, edges), epsilon)
    cats = sorted(set(pd.unique(ref)) | set(pd.unique(cur)), key=str)
    return psi(shares(ref, categories=cats), shares(cur, categories=cats), epsilon)


def input_drift_checks(ref: pd.DataFrame, cur: pd.DataFrame, mon: dict) -> list[dict]:
    d = mon["input_drift"]
    rows = []
    for feature, spec in d["features"].items():
        value = feature_psi(ref[feature], cur[feature], spec, d["epsilon"])
        rows.append(check("input_psi", feature, value, None,
                          f"warning > {d['psi_warning']}, alert > {d['psi_alert']}",
                          classify(value, d["psi_warning"], d["psi_alert"])))
    return rows


# ------------------------------------------------------------------ accuracy
def accuracy_checks(ref: pd.DataFrame, cur: pd.DataFrame, cfg: dict) -> list[dict]:
    """Overall MAE change and the Stage 01 rates; per-group within-$2.50 drop."""
    k, mon = cfg["business"]["kpi_targets"], cfg["monitoring"]
    a = mon["accuracy"]
    mr = regression_metrics(ref.fare_amount, ref.pred_selected, k["accuracy_band_usd"], k["large_error_usd"])
    mc = regression_metrics(cur.fare_amount, cur.pred_selected, k["accuracy_band_usd"], k["large_error_usd"])
    inc = mc["mae"] / mr["mae"] - 1
    rows = [
        check("mae_increase", "all", inc, 0.0, f"alert > {a['mae_increase_alert']:+.0%}",
              classify(inc, alert=a["mae_increase_alert"])),
        check("within_band_rate", "all", mc["within_band_rate"], mr["within_band_rate"],
              f"alert < {k['accuracy_rate_min']:.0%}",
              classify(mc["within_band_rate"], alert=k["accuracy_rate_min"], higher_is_worse=False)),
        check("large_over_estimate_rate", "all", mc["large_over_estimate_rate"],
              mr["large_over_estimate_rate"], f"alert > {k['large_over_estimate_rate_max']:.0%}",
              classify(mc["large_over_estimate_rate"], alert=k["large_over_estimate_rate_max"])),
        check("large_under_estimate_rate", "all", mc["large_under_estimate_rate"],
              mr["large_under_estimate_rate"], f"alert > {k['large_under_estimate_rate_max']:.0%}",
              classify(mc["large_under_estimate_rate"], alert=k["large_under_estimate_rate_max"])),
    ]
    band, drop = k["accuracy_band_usd"], a["group_within_band_drop_warning"]
    for g in MONITOR_GROUPS:
        r, c = ref[ref.trip_group == g], cur[cur.trip_group == g]
        if len(r) == 0 or len(c) == 0:
            continue
        rr = float(np.mean(np.abs(r.pred_selected - r.fare_amount) <= band))
        cr = float(np.mean(np.abs(c.pred_selected - c.fare_amount) <= band))
        rows.append(check("group_within_band_drop", g, rr - cr, rr, f"warning > {drop:.0%} points",
                          classify(rr - cr, warning=drop)))
    return rows


# ------------------------------------------------------------------ price ranges
def range_coverage(fare, pred, groups, ranges: dict) -> pd.Series:
    """Share of meter fares inside the quoted range, per range group (low end never below 0)."""
    df = pd.DataFrame({"fare": np.asarray(fare, dtype=np.float64),
                       "pred": np.asarray(pred, dtype=np.float64), "group": np.asarray(groups)})
    low = df.pred + df.group.map(lambda g: ranges[g]["low_offset"])
    high = df.pred + df.group.map(lambda g: ranges[g]["high_offset"])
    df["inside"] = (df.fare >= low.clip(lower=0)) & (df.fare <= high)
    return df.groupby("group")["inside"].mean()


def range_checks(cur: pd.DataFrame, ranges: dict, mon: dict) -> list[dict]:
    p = mon["price_ranges"]
    cov = range_coverage(cur.fare_amount, cur.pred_selected, cur.range_group, ranges)
    return [check("range_coverage", g, float(v), p["coverage_expected"],
                  f"warning < {p['coverage_warning_min']:.0%}",
                  classify(float(v), warning=p["coverage_warning_min"], higher_is_worse=False))
            for g, v in cov.items()]


# ------------------------------------------------------------------ operations
def no_quote_share(miles, rules: dict) -> float:
    m = np.asarray(miles, dtype=np.float64)
    return float(np.mean((m < rules["min_straight_miles"]) | (m > rules["max_straight_miles"])))


def operations_checks(ref: pd.DataFrame, cur: pd.DataFrame, cfg: dict) -> list[dict]:
    rules, limit = cfg["deployment"]["rules"], cfg["monitoring"]["operations"]["no_quote_ratio_warning"]
    r, c = no_quote_share(ref.haversine_miles, rules), no_quote_share(cur.haversine_miles, rules)
    ratio = c / r if r else (np.inf if c else 1.0)
    return [check("no_quote_share", "all", c, r, f"warning > {limit:g}x reference",
                  classify(ratio, warning=limit))]


# ------------------------------------------------------------------ decision
def decision(levels, mon: dict) -> str:
    """Retrain / investigate / no action for one month (the 2-month rule is applied over months)."""
    levels = list(levels)
    if sum(lv == ALERT for lv in levels) >= mon["retrain_rule"]["alerts_to_retrain"]:
        return "retrain"
    if any(lv == WARNING for lv in levels):
        return "watch: investigate if warnings repeat next month"
    return "no action"
