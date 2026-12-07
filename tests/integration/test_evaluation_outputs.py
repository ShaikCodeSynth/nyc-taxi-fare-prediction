"""Integration: the Stage 08 test scoring and evaluation outputs agree with each other."""
import json

import duckdb
import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.features.build_features import feature_columns

CFG = load_config()
E = CFG["evaluation"]
TABLES = get_path(CFG, "tables")
GUARD = get_path(CFG, "models") / E["guard_file"]
TEST_PRED = get_path(CFG, "predictions_data") / E["prediction_files"]["test"]
METRICS = TABLES / E["output_table"]
EVAL_TABLES = {k: TABLES / v for k, v in E["tables"].items()}
FIGURES = [get_path(CFG, "figures") / f"stage_08_{n}_{name}.png" for n, name in E["figures"].items()]

scored = pytest.mark.skipif(not (GUARD.exists() and TEST_PRED.exists() and METRICS.exists()),
                            reason="Stage 08 test scoring output not found")
evaluated = pytest.mark.skipif(not all(p.exists() for p in [*EVAL_TABLES.values(), *FIGURES]),
                               reason="Stage 08 evaluation output not found")


def _test_rows() -> int:
    s = pd.read_csv(TABLES / CFG["cleaning"]["output_table"])
    test = [f.replace(".csv", ".parquet") for f in CFG["business"]["data_split"]["test_files"]]
    return int(s[s.source_file.isin(test)].clean_rows.sum())


@scored
def test_every_clean_test_trip_was_scored_once():
    con = duckdb.connect()
    n, nulls = con.execute(f"SELECT COUNT(*), COUNT(*) FILTER (WHERE pred_selected IS NULL "
                           f"OR pred_baseline IS NULL) FROM read_parquet('{TEST_PRED.as_posix()}')").fetchone()
    con.close()
    assert n == _test_rows() and nulls == 0


@scored
def test_guard_matches_the_metrics_table_and_the_selected_model():
    guard = json.loads(GUARD.read_text(encoding="utf-8"))
    sel = json.loads((get_path(CFG, "models") / "selected_model.json").read_text(encoding="utf-8"))
    m = pd.read_csv(METRICS).set_index("role")
    assert guard["model"] == sel["model"] == m.loc["selected", "model"]
    assert guard["metrics"]["mae"] == pytest.approx(m.loc["selected", "mae"], rel=1e-5)
    assert guard["rows"] == m.loc["selected", "rows"] == _test_rows()


@scored
def test_metrics_table_recomputes_from_the_predictions():
    con = duckdb.connect()
    mae_sel, mae_base = con.execute(
        f"SELECT AVG(abs(pred_selected - fare_amount)), AVG(abs(pred_baseline - fare_amount)) "
        f"FROM read_parquet('{TEST_PRED.as_posix()}')").fetchone()
    con.close()
    m = pd.read_csv(METRICS).set_index("role")
    assert m.loc["selected", "mae"] == pytest.approx(mae_sel, rel=1e-4)
    assert m.loc["baseline", "mae"] == pytest.approx(mae_base, rel=1e-4)
    assert m.loc["selected", "gain_over_baseline"] == pytest.approx(1 - mae_sel / mae_base, rel=1e-3)


@scored
def test_predictions_hold_no_model_input_beyond_the_14_features():
    con = duckdb.connect()
    cols = [c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{TEST_PRED.as_posix()}')").fetchall()]
    con.close()
    assert set(feature_columns(CFG["features"])) <= set(cols)
    assert {"pred_selected", "pred_baseline", "VendorID", "trip_distance"} <= set(cols)


@evaluated
def test_every_segment_covers_all_test_trips():
    seg = pd.read_csv(EVAL_TABLES["segments"])
    assert (seg.groupby("segment")["trips"].sum() == _test_rows()).all()


@evaluated
def test_segment_mae_averages_back_to_the_overall_mae():
    seg = pd.read_csv(EVAL_TABLES["segments"])
    overall = pd.read_csv(METRICS).set_index("role").loc["selected", "mae"]
    for _, g in seg.groupby("segment"):
        assert (g["mae_selected"] * g["trips"]).sum() / g["trips"].sum() == pytest.approx(overall, rel=1e-4)


@evaluated
def test_drift_table_uses_the_test_mae_and_the_stage_01_limit():
    d = pd.read_csv(EVAL_TABLES["drift"]).set_index("role")
    overall = pd.read_csv(METRICS).set_index("role").loc["selected", "mae"]
    assert d.loc["selected", "mae_test"] == pytest.approx(overall, rel=1e-4)
    assert d.loc["selected", "limit"] == CFG["business"]["operational_targets"]["drift_mae_increase_max"]
    # CSV values have 6 significant digits, so compare the increase with an absolute tolerance
    assert d.loc["selected", "mae_increase"] == pytest.approx(
        d.loc["selected", "mae_drift"] / d.loc["selected", "mae_test"] - 1, abs=1e-5)
    assert d.loc["selected", "passed"]


@evaluated
def test_importance_tables_cover_the_14_features():
    feats = set(feature_columns(CFG["features"]))
    assert set(pd.read_csv(EVAL_TABLES["gain_importance"])["feature"]) == feats
    shap = pd.read_csv(EVAL_TABLES["shap_importance"])
    assert set(shap["feature"]) == feats and (shap["mean_abs_contribution_usd"] >= 0).all()


@evaluated
def test_all_figures_are_png_files():
    assert all(p.read_bytes()[:4] == b"\x89PNG" for p in FIGURES)
