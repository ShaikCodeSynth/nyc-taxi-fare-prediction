"""Fetch the selected model when it is not on disk (Stage 09, live demo).

The LightGBM model file (235 MB) is too large for git. For the hosted app it is attached,
xz-compressed (65 MB), to the GitHub release; config.yaml (deployment.model_download) holds
its URL and SHA-256. On a fresh machine the file is downloaded once, checked against the
SHA-256 (a changed or damaged file is refused), unpacked and saved next to the JSON record.
If the model file already exists nothing is downloaded.
"""
from __future__ import annotations

import hashlib
import json
import lzma
import shutil
import urllib.request
from pathlib import Path

from nyc_taxi_fare.config import get_path

CHUNK = 1 << 20


class ModelDownloadError(RuntimeError):
    """The model could not be fetched or failed the SHA-256 check."""


def selected_model_path(cfg: dict) -> Path:
    models = get_path(cfg, "models")
    record = json.loads((models / cfg["deployment"]["model_record"]).read_text(encoding="utf-8"))
    return models.parent / record["file"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def ensure_model(cfg: dict, timeout_s: float = 300) -> Path:
    """Path of the selected model; download, verify and unpack it first if it is missing."""
    target = selected_model_path(cfg)
    if target.exists():
        return target
    spec = cfg["deployment"].get("model_download")
    if not spec:
        raise ModelDownloadError(f"model not found: {target} (run the model training, setup step 13)")
    target.parent.mkdir(parents=True, exist_ok=True)
    archive = target.parent / (target.name + ".xz.part")
    unpacked = target.parent / (target.name + ".part")
    try:
        with urllib.request.urlopen(spec["url"], timeout=timeout_s) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f, CHUNK)
        got = sha256(archive)
        if got != spec["sha256"]:
            raise ModelDownloadError(f"SHA-256 mismatch for {spec['url']}: expected {spec['sha256']}, got {got}")
        with lzma.open(archive, "rb") as src, open(unpacked, "wb") as dst:
            shutil.copyfileobj(src, dst, CHUNK)
        unpacked.replace(target)                       # appears only when complete
    except (OSError, lzma.LZMAError) as exc:
        raise ModelDownloadError(f"could not fetch the model from {spec['url']}: {exc}") from exc
    finally:
        archive.unlink(missing_ok=True)
        unpacked.unlink(missing_ok=True)
    return target
