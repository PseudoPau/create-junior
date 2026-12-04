"""Resolve the writable data directory independently of bundled code assets."""
from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    configured = os.getenv("CREATE_JUNIOR_DATA_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parents[2] / ".data"
