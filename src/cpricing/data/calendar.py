"""Time conventions shared by every weekly panel.

Weeks start on Sunday because the toll started on Sunday, January 5, 2025. With Sunday weeks no
week mixes untreated and treated days.

`BANDS` split the day so that toll-peak hours can be isolated (weekdays 5am-9pm, weekends
9am-9pm) and so that the morning and evening commutes can be told apart.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

BANDS = {0: "00-05", 5: "05-09", 9: "09-16", 16: "16-21", 21: "21-24"}
_EDGES = np.array(sorted(BANDS))


def band_of(hour) -> np.ndarray:
    hour = np.asarray(hour, dtype=int)
    return _EDGES[np.searchsorted(_EDGES, hour, side="right") - 1]


def band_sql(hour_expr: str) -> str:
    """SoQL/SQL-agnostic list of (condition, start hour) pairs, from latest to earliest."""
    return ", ".join(f"{hour_expr} >= {e}, {e}" for e in _EDGES[::-1])


def week_of(dates) -> pd.Series:
    d = pd.to_datetime(pd.Series(dates)).dt.normalize()
    return d - pd.to_timedelta((d.dt.day_of_week + 1) % 7, unit="D")


def is_weekend(dates) -> pd.Series:
    return pd.to_datetime(pd.Series(dates)).dt.day_of_week >= 5


def is_toll_peak(band, weekend) -> np.ndarray:
    """Peak toll applies 5am-9pm on weekdays and 9am-9pm on weekends."""
    band, weekend = np.asarray(band), np.asarray(weekend, dtype=bool)
    return (band < 21) & np.where(weekend, band >= 9, band >= 5)
