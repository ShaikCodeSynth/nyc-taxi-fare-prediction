"""Unit tests: the evaluation plan (config.yaml, evaluation) is consistent with earlier stages."""
from nyc_taxi_fare.config import get_path, load_config
from nyc_taxi_fare.features.build_features import EVALUATION_ONLY, KEEP, feature_columns

CFG = load_config()
E = CFG["evaluation"]
FEATURES = feature_columns(CFG["features"])


def test_plan_is_approved_and_scores_the_selected_model_and_the_baseline():
    assert E["status"] == "approved"
    assert E["models"] == ["selected", "baseline"]


def test_segments_use_features_or_evaluation_only_columns():
    s = E["segments"]
    singles = [s["hour"], s["day_type"], s["vendor"]]
    assert set(singles + s["airport"]) <= set(FEATURES) | set(EVALUATION_ONLY)
    assert s["vendor"] in EVALUATION_ONLY


def test_airport_segments_are_all_airport_features():
    assert E["segments"]["airport"] == CFG["features"]["model_features"]["airports"]


def test_distance_bands_increase_and_cover_stage_04_range():
    bands = E["segments"]["distance_band"]
    assert bands == sorted(bands) and len(set(bands)) == len(bands)
    assert bands[0] == 0 and bands[-1] >= 100


def test_evaluation_only_columns_are_kept_but_never_features():
    assert set(EVALUATION_ONLY) <= set(KEEP)
    assert not set(EVALUATION_ONLY) & set(FEATURES)


def test_drift_limit_matches_the_stage_01_target():
    assert E["drift_mae_increase_max"] == \
        CFG["business"]["operational_targets"]["drift_mae_increase_max"]


def test_test_and_drift_months_are_the_stage_01_split():
    split = CFG["business"]["data_split"]
    assert len(split["test_files"]) == 1 and len(split["drift_files"]) == 1
    assert not set(split["test_files"]) & set(split["train_files"])
    assert not set(split["drift_files"]) & set(split["train_files"])


def test_output_locations():
    assert get_path(CFG, "predictions_data").name == "predictions"
    assert set(E["prediction_files"]) == {"test", "drift"}
    assert all(f.endswith(".parquet") for f in E["prediction_files"].values())
    assert E["guard_file"].endswith(".json")


def test_explain_chart_and_drift_samples_are_reasonable():
    assert 100_000 <= E["drift_sample_rows"] <= 20_000_000
    assert 1_000 <= E["explain_sample_rows"] <= 1_000_000
    assert E["explain_sample_rows"] <= E["chart_sample_rows"] <= 1_000_000
    assert E["random_seed"] == CFG["modeling"]["random_seed"]


def test_every_figure_and_table_name_is_stage_08():
    assert all(v.startswith("stage_08_") for v in E["tables"].values())
    assert list(E["figures"]) == [f"{i:02d}" for i in range(1, len(E["figures"]) + 1)]
