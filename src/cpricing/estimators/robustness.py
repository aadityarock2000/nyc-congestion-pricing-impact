"""Checks that try to break the estimate."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..panel import Panel
from .base import Estimate, pct
from .did import did


def placebo_year(panel: Panel, method, holdout, baseline, **kw) -> Estimate:
    """Pretend the toll began a year early. Nothing happened, so the answer should be near zero.

    The result is the natural yardstick for the real estimate: it is how far the treated and
    comparison groups drift apart in a year without a toll.
    """
    y = panel.y[panel.y.index < baseline[1]]
    sub = Panel(y, panel.treated, panel.controls, panel.weights, panel.names)
    return method(sub, holdout, baseline, **kw)


def drift_sensitivity(effect: Estimate, placebo: Estimate, years_ahead: float = 1.0) -> dict:
    """How strong can a violation of parallel trends be before the conclusion fails?

    In the spirit of Rambachan and Roth (2023), assume the post-period bias is at most M times the
    drift seen in the holdout year. `breakdown_m` is the largest M at which the 95% interval still
    excludes zero. This is a plug-in version: it does not add the drift's own sampling error.
    """
    drift = abs(placebo.effect) * years_ahead
    nearest = 0.0 if effect.lo <= 0 <= effect.hi else min(abs(effect.lo), abs(effect.hi))
    grid = np.linspace(0, 3, 13)
    return {
        "drift_pct": float(pct(placebo.effect)),
        "breakdown_m": float(nearest / drift) if drift > 0 else float("inf"),
        "curve": pd.DataFrame(
            {"m": grid, "lo": effect.lo - grid * drift, "hi": effect.hi + grid * drift}
        ),
    }


def leave_one_out(panel: Panel, baseline, post) -> pd.DataFrame:
    """Re-estimate the DiD without each comparison unit in turn."""
    rows = []
    for u in panel.controls:
        rest = [c for c in panel.controls if c != u]
        sub = Panel(panel.y, panel.treated, rest, panel.weights, panel.names)
        rows.append({"dropped": panel.names.get(u, u), "effect_pct": did(sub, baseline, post).pct})
    return pd.DataFrame(rows)
