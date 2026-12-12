"""Config loading. Thresholds come from config.yaml; secrets come from the environment only."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).with_name("config.yaml")


def load_config(path: str | os.PathLike | None = None) -> dict:
    with open(path or DEFAULT_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def require_env(name: str, environ: dict | None = None) -> str:
    """Return a required environment variable, or fail naming it (never printing any value)."""
    value = (environ if environ is not None else os.environ).get(name, "").strip()
    if not value:
        raise RuntimeError(f"Set {name} in .env (see .env.example).")
    return value
