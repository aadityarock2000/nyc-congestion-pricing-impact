"""Date windows, shared by the panel builder and the estimators."""

from __future__ import annotations

import numpy as np
import pandas as pd


def masks(index: pd.DatetimeIndex, window) -> np.ndarray:
    """Periods inside [start, end). Monthly rows are placed by mid-month, so January 2025 counts
    as treated although the toll began on the 5th."""
    lo, hi = window
    monthly = len(index) > 1 and (index[1] - index[0]).days > 10
    at = index + pd.Timedelta(days=14) if monthly else index
    m = np.asarray(at >= lo)
    return m if hi is None else m & np.asarray(at < hi)
