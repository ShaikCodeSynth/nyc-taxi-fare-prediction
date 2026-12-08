# ADR-0008: Ship the model as a checksummed release asset, not in git

- **Status:** Accepted
- **Date:** 2026-12-07 (release v1.1.0)

## Context
The model file is 235 MB. GitHub refuses files over 100 MB, and large binaries in git make every
clone slow for ever. The live demo runs on a fresh server (Streamlit Community Cloud) that starts
with only the repository. A downloaded model must be exactly the one that was evaluated.

## Options
1. **Git LFS** - keeps the file next to the code, but has a small free bandwidth quota and every
   deploy would use it.
2. **Cloud object storage** (S3, GCS) - the production answer, but needs an account, credentials
   and cost for a public demo.
3. **GitHub release asset**, compressed, with its SHA-256 in the config.

## Decision
Option 3. The model is attached to release v1.1.0 as `lightgbm_huber.txt.xz` (64.9 MB, xz).
`serving/model_store.ensure_model` downloads it on first start, **refuses it unless the SHA-256
matches the value in `configs/config.yaml`**, unpacks it to a temporary file and only then moves
it into place. The repository keeps the model's JSON record (`models/selected_model.json`).

## Consequences
- The model version is pinned by a checksum in a reviewed config file: a release that changes
  the model needs a config change, which goes through CI.
- A corrupted or swapped download fails loudly (`ModelDownloadError`) instead of serving a wrong
  model. Six unit tests cover the download, checksum and unpack paths.
- Rollback = point the config at the previous release asset and its checksum.
- Cold start pays the download once per server (64.9 MB). For production, the same pattern moves
  to object storage or a model registry.
