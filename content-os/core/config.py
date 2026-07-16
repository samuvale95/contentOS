"""Load config.yaml — thresholds and paths live here, not as hardcoded
constants in the core modules, so they can be tuned without touching code."""

from __future__ import annotations

from pathlib import Path

import yaml


def load_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f) or {}
