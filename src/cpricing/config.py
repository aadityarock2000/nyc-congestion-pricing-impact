"""Load the study design from config/study.yaml."""

from __future__ import annotations

from functools import lru_cache

import pandas as pd
import yaml

from .paths import CONFIG


@lru_cache
def config() -> dict:
    cfg = yaml.safe_load(CONFIG.read_text())
    cfg["treatment_start"] = pd.Timestamp(cfg["treatment_start"])
    cfg["windows"] = {
        k: tuple(None if v is None else pd.Timestamp(v) for v in w)
        for k, w in cfg["windows"].items()
    }
    return cfg


def outcome(name: str) -> dict:
    return config()["outcomes"][name]
