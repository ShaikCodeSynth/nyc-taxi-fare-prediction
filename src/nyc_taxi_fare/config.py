"""Load the project configuration (configs/config.yaml)."""
from __future__ import annotations

from pathlib import Path

import yaml

# src/nyc_taxi_fare/config.py -> parents[2] is the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "config.yaml"

REQUIRED_SECTIONS = ("project", "paths", "raw_data", "logging")


def load_config(config_path: Path | str = DEFAULT_CONFIG_PATH) -> dict:
    """Read config.yaml and check that all required sections exist."""
    config_path = Path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    missing = [s for s in REQUIRED_SECTIONS if s not in (config or {})]
    if missing:
        raise KeyError(f"Config is missing sections: {missing}")
    return config


def get_path(config: dict, key: str) -> Path:
    """Full path for a key in the 'paths' section, e.g. get_path(cfg, 'raw_data')."""
    if key not in config["paths"]:
        raise KeyError(f"Unknown path key '{key}'. Available: {list(config['paths'])}")
    return PROJECT_ROOT / config["paths"][key]
