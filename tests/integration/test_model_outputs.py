"""Integration: the Stage 07 models, comparison table and selection record agree."""
import json
from pathlib import Path

import pandas as pd
import pytest

from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.features.build_features import feature_columns
from nyc_taxi_fare.modeling import lightgbm_model as lm
from nyc_taxi_fare.modeling.baseline import LinearBaseline

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CFG = load_config()
MC = CFG["modeling"]
MODELS = get_path(CFG, "models")
TABLE = get_path(CFG, "tables") / MC["output_table"]
SELECTED = MODELS / "selected_model.json"
NAMES = ["baseline_linear"] + [f"lightgbm_{o}" for o in MC["lightgbm"]["objectives"]]

pytestmark = pytest.mark.skipif(not (TABLE.exists() and SELECTED.exists()),
                                reason="Stage 07 output not found - run the model training first")
# the LightGBM files are too large for git (a fresh clone has only the JSON records)
needs_model_files = pytest.mark.skipif(
    not all((MODELS / f"{n}.txt").exists() for n in NAMES if n.startswith("lightgbm_")),
    reason="LightGBM model files not found - run the model training first")


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(TABLE)


@pytest.fixture(scope="module")
def selected():
    return json.loads(SELECTED.read_text(encoding="utf-8"))


def test_one_row_per_planned_model(table):
    assert table["model"].tolist() == NAMES


@needs_model_files
def test_every_model_file_exists_and_loads():
    assert LinearBaseline.load(MODELS / "baseline_linear.json").feature == MC["baseline"]["feature"]
    for o in MC["lightgbm"]["objectives"]:
        assert lm.load_model(MODELS / f"lightgbm_{o}.txt").feature_name() == feature_columns(CFG["features"])


def test_all_models_used_the_same_rows(table):
    assert table["rows_fit"].nunique() == 1 and table["rows_validation"].nunique() == 1


def test_lightgbm_stopped_early_unless_the_cap_was_accepted(table):
    """A model at the tree cap is only allowed if that decision is recorded in config."""
    cap = MC["lightgbm"]["params"]["n_estimators"]
    accepted = set(MC["lightgbm"].get("accepted_at_cap", []))
    for _, r in table[table["objective"] != "ols"].iterrows():
        assert 0 < r["trees"] <= cap, r["model"]
        if r["objective"] not in accepted:
            assert r["trees"] < cap, f"{r['model']} hit the cap without an approved decision"


def test_exactly_one_selected_and_it_has_the_lowest_mae(table):
    assert table["selected"].sum() == 1
    assert table.loc[table["selected"], "mae"].iloc[0] == table["mae"].min()


@needs_model_files
def test_selection_record_matches_the_table(table, selected):
    row = table.loc[table["selected"]].iloc[0]
    assert selected["model"] == row["model"]
    assert selected["validation_metrics"]["mae"] == pytest.approx(row["mae"], rel=1e-5)
    assert (PROJECT_ROOT / selected["file"]).exists()
    assert selected["features"] == feature_columns(CFG["features"])


def test_selected_model_beats_the_baseline(table):
    base = table.loc[table["model"] == "baseline_linear"].iloc[0]
    best = table.loc[table["selected"]].iloc[0]
    assert best["mae"] < base["mae"] and best["targets_met"] >= base["targets_met"]


def test_targets_met_column_counts_the_flags(table):
    flags = [c for c in table.columns if c.startswith("met_")]
    assert len(flags) == len(MC["metrics"])
    assert (table[flags].sum(axis=1) == table["targets_met"]).all()
