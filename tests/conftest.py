from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cpricing.panel import Panel, season

BASE = (pd.Timestamp("2024-01-07"), pd.Timestamp("2025-01-05"))
HOLD = (pd.Timestamp("2023-01-01"), pd.Timestamp("2024-01-07"))
POST = (pd.Timestamp("2025-01-05"), pd.Timestamp("2026-01-04"))


def simulate(effect=0.05, n_tr=20, n_co=60, trend=0.0, shared=0.0, seasonal=0.1, seed=0) -> Panel:
    """Weekly log outcomes with unit levels, common shocks, group seasonality and a known effect.

    trend:  extra yearly growth of the treated group (breaks parallel trends)
    shared: size of persistent shocks that hit all treated units together
    """
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2023-01-01", "2025-12-28", freq="7D")
    t, n = len(idx), n_tr + n_co
    treated = np.arange(n) < n_tr
    post = np.asarray(idx >= POST[0])
    y = rng.normal(8, 1, n) + rng.normal(0, 0.03, (t, 1)) + rng.normal(0, 0.03, (t, n))
    y = y + seasonal * np.cos(2 * np.pi * season(idx) / 12)[:, None] * treated
    y = y + trend * (np.arange(t) / 52)[:, None] * treated
    ar = np.zeros(t)
    for i in range(1, t):
        ar[i] = 0.7 * ar[i - 1] + rng.normal(0, shared)
    y = y + ar[:, None] * treated
    y = y + np.outer(post, treated) * effect + np.outer(post, rng.normal(0, 0.02, n))
    cols = [f"u{i}" for i in range(n)]
    return Panel(
        pd.DataFrame(y, idx, cols),
        cols[:n_tr],
        cols[n_tr:],
        pd.Series(1.0, cols),
        {c: c for c in cols},
    )


@pytest.fixture(scope="session")
def has_data():
    root = Path(__file__).resolve().parents[1]
    if not (root / "data" / "processed" / "subway.parquet").exists():
        pytest.skip("processed panels are not present")
