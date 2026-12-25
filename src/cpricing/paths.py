"""Project locations, overridable for tests with CPRICING_ROOT."""

import os
from pathlib import Path

ROOT = Path(os.environ.get("CPRICING_ROOT", Path(__file__).resolve().parents[2]))
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"  # download cache, not committed
RESULTS = ROOT / "results"
CONFIG = ROOT / "config" / "study.yaml"
