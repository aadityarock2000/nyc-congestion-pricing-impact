"""Causal estimators. All of them take a Panel and return an Estimate in log points."""

from .base import Estimate
from .did import did, drift_adjusted, event_study, unit_changes
from .synth import sdid, synthetic_control

METHODS = {
    "did": ("Difference-in-differences", did),
    "sc": ("Synthetic control", synthetic_control),
    "sdid": ("Synthetic difference-in-differences", sdid),
}

__all__ = [
    "METHODS",
    "Estimate",
    "did",
    "drift_adjusted",
    "event_study",
    "sdid",
    "synthetic_control",
    "unit_changes",
]
