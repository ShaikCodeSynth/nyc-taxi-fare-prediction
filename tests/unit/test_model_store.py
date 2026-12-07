"""Unit tests: fetching the model for the live demo (serving/model_store.py), with local files."""
import copy
import hashlib
import json
import lzma

import pytest

from nyc_taxi_fare.config import load_config
from nyc_taxi_fare.serving.model_store import ModelDownloadError, ensure_model, selected_model_path

CFG = load_config()
MODEL_TEXT = b"tree\nversion=v4\n" * 1000          # stand-in for the LightGBM text file


@pytest.fixture
def setup(tmp_path):
    """A models folder with only the JSON record, and a release archive served as a file:// URL."""
    models = tmp_path / "models"
    models.mkdir()
    (models / CFG["deployment"]["model_record"]).write_text(
        json.dumps({"file": "models/lightgbm_huber.txt"}), encoding="utf-8")
    archive = tmp_path / "release" / "lightgbm_huber.txt.xz"
    archive.parent.mkdir()
    archive.write_bytes(lzma.compress(MODEL_TEXT))
    cfg = copy.deepcopy(CFG)
    cfg["paths"]["models"] = str(models)
    cfg["deployment"]["model_download"] = {"url": archive.as_uri(),
                                           "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}
    return cfg, models


def test_downloads_verifies_and_unpacks_a_missing_model(setup):
    cfg, models = setup
    path = ensure_model(cfg)
    assert path == models / "lightgbm_huber.txt" and path.read_bytes() == MODEL_TEXT
    assert sorted(p.name for p in models.iterdir()) == ["lightgbm_huber.txt", "selected_model.json"]


def test_existing_model_is_not_downloaded_again(setup):
    cfg, models = setup
    (models / "lightgbm_huber.txt").write_bytes(b"local model")
    cfg["deployment"]["model_download"]["url"] = "file:///does/not/exist.xz"
    assert ensure_model(cfg).read_bytes() == b"local model"


def test_wrong_sha256_is_refused_and_leaves_nothing_behind(setup):
    cfg, models = setup
    cfg["deployment"]["model_download"]["sha256"] = "0" * 64
    with pytest.raises(ModelDownloadError, match="SHA-256 mismatch"):
        ensure_model(cfg)
    assert sorted(p.name for p in models.iterdir()) == ["selected_model.json"]


def test_unreachable_url_gives_a_clear_error(setup):
    cfg, _ = setup
    cfg["deployment"]["model_download"]["url"] = "file:///does/not/exist.xz"
    with pytest.raises(ModelDownloadError, match="could not fetch"):
        ensure_model(cfg)


def test_no_download_settings_points_to_the_training_step(setup):
    cfg, _ = setup
    del cfg["deployment"]["model_download"]
    with pytest.raises(ModelDownloadError, match="setup step 13"):
        ensure_model(cfg)


def test_project_record_points_to_the_selected_model():
    assert selected_model_path(CFG).name == "lightgbm_huber.txt"
