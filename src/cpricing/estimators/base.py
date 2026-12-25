from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def pct(log_points):
    """Convert log points to a percent change."""
    return 100 * np.expm1(log_points)


@dataclass
class Estimate:
    """An average effect over the post window, in log points, with a 95% interval."""

    method: str
    effect: float
    lo: float
    hi: float
    se: float
    p_value: float
    n_treated: int
    n_control: int
    actual: pd.Series | None = None  # treated outcome, log
    counterfactual: pd.Series | None = None  # estimated no-toll path, log
    details: dict = field(default_factory=dict)

    @property
    def pct(self) -> float:
        return float(pct(self.effect))

    @property
    def pct_ci(self) -> tuple[float, float]:
        return float(pct(self.lo)), float(pct(self.hi))

    def row(self) -> dict:
        lo, hi = self.pct_ci
        return {
            "method": self.method,
            "effect_pct": self.pct,
            "ci_low_pct": lo,
            "ci_high_pct": hi,
            "p_value": self.p_value,
            "n_treated": self.n_treated,
            "n_control": self.n_control,
        }
