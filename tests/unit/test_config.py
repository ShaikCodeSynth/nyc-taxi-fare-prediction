"""Unit tests for nyc_taxi_fare.config."""
from pathlib import Path

import pytest

from nyc_taxi_fare.config import PROJECT_ROOT, REQUIRED_SECTIONS, get_path, load_config


def test_project_root_contains_config_file():
    assert (PROJECT_ROOT / "configs" / "config.yaml").is_file()


def test_load_config_has_all_required_sections():
    cfg = load_config()
    for section in REQUIRED_SECTIONS:
        assert section in cfg


def test_get_path_returns_absolute_path_inside_project():
    cfg = load_config()
    path = get_path(cfg, "raw_data")
    assert path.is_absolute()
    assert path == PROJECT_ROOT / "data" / "raw"


def test_get_path_unknown_key_raises_key_error():
    cfg = load_config()
    with pytest.raises(KeyError, match="Unknown path key"):
        get_path(cfg, "does_not_exist")


def test_load_config_missing_file_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.yaml")


def test_load_config_missing_section_raises(tmp_path: Path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("project:\n  name: test\n", encoding="utf-8")
    with pytest.raises(KeyError, match="missing sections"):
        load_config(bad)
