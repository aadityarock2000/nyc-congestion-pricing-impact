"""Turn stored aggregates into a balanced time x unit matrix of log outcomes."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import config, outcome
from .data.build import load
from .data.calendar import is_toll_peak
from .windows import masks

NEW_YORK_REGION = "New York--Jersey City"
DAY_TYPES = ("all", "weekday", "weekend")
HOURS = ("all", "toll_peak", "overnight")


@dataclass
class Panel:
    """y is log(outcome): rows are periods, columns are units, treated units first."""

    y: pd.DataFrame
    treated: list[str]
    controls: list[str]
    weights: pd.Series
    names: dict[str, str]
    excluded: dict[str, str] = field(default_factory=dict)

    @property
    def periods_per_year(self) -> int:
        gap = np.median(np.diff(self.y.index.values).astype("timedelta64[D]").astype(int))
        return 52 if gap < 10 else 12

    def group_mean(self, units: list[str]) -> pd.Series:
        w = self.weights[units]
        return (self.y[units] * w).sum(axis=1) / w.sum()

    def gap(self) -> pd.Series:
        return self.group_mean(self.treated) - self.group_mean(self.controls)


def season(index: pd.DatetimeIndex) -> np.ndarray:
    """Calendar month of each period. Weekly rows are placed by their Wednesday."""
    weekly = len(index) > 1 and (index[1] - index[0]).days < 10
    return np.asarray((index + pd.Timedelta(days=3 if weekly else 0)).month)


def _filter(df: pd.DataFrame, day_type: str, hours: str) -> pd.DataFrame:
    if day_type != "all":
        df = df[df["weekend"] == (day_type == "weekend")]
    if hours != "all":
        peak = is_toll_peak(df["band"], df["weekend"])
        df = df[peak if hours == "toll_peak" else ~peak]
    return df


def _speed_matrix(df: pd.DataFrame, time: str) -> tuple[pd.DataFrame, pd.Series]:
    s = df.groupby([time, "unit"])[["miles", "hours"]].sum()
    return (s["miles"] / s["hours"]).unstack(), s["hours"].unstack()


def _group_masks(name: str) -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    """Unit table (index: unit, column: name) and boolean masks for each treatment/control group."""
    if name == "subway":
        u = load("stations").dropna(subset=["zone_share"]).set_index("unit")
        out = ~u["cbd"]
        median = u.loc[out, "zone_share"].median()
        return u, {
            "in_zone": u["cbd"],
            "all_outside": out,
            "outer_boroughs": u["borough"].isin(["Bk", "Q", "Bx"]),
            "upper_manhattan": out & u["borough"].eq("M"),
            "low_exposure": out & (u["zone_share"] <= median),
            "high_exposure": out & (u["zone_share"] > median),
        }
    if name == "taxi_speeds":
        u = load("taxi_zones").set_index("unit")
        outer = u["borough"].isin(["Brooklyn", "Queens", "Bronx"])
        upper = u["borough"].eq("Manhattan") & ~u["cbd"]
        return u, {
            "in_zone": u["cbd"],
            "outer_boroughs": outer,
            "upper_manhattan": upper,
            "all_outside": outer | upper,
        }
    if name == "crossings":
        u = pd.DataFrame(index=sorted(load("crossings")["unit"].unique()))
        u["name"] = u.index
        n = u["name"].str
        tunnels = n.contains("Tunnel")
        return u, {
            "zone_tunnels": tunnels,
            "outer_bridges": ~tunnels & ~n.contains("Kennedy|Hudson"),
            "all_other": ~tunnels,
        }
    if name == "bus_speeds":
        b = load("bus_speeds")[["unit", "route_id", "inside"]].drop_duplicates()
        entering = set(b.loc[b["inside"], "route_id"])
        u = b.set_index("unit")
        u["name"] = u.index
        same = ~u["inside"] & u["route_id"].isin(entering)
        return u, {
            "in_zone": u["inside"],
            "same_routes": same,
            "other_routes": ~u["inside"] & ~u["route_id"].isin(entering),
        }
    if name == "subway_system":
        d = load("national_transit")
        d["unit"] = d["ntd_id"].astype(str) + "-" + d["mode"]
        u = d.drop_duplicates("unit").set_index("unit")
        u["name"] = u["agency"] + " (" + u["mode"] + ")"
        ny = u["uza_name"].fillna("").str.startswith(NEW_YORK_REGION)
        return u, {
            "new_york": u["agency"].eq("MTA New York City Transit") & u["mode"].eq("HR"),
            "us_rail": ~ny,
            "us_rail_ex_dc": ~ny & ~u["uza_name"].fillna("").str.startswith("Washington"),
            "us_metros": ~ny & u["mode"].eq("HR"),
        }
    raise KeyError(name)


def _matrix(name: str, day_type: str, hours: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Outcome in natural units and the volume used as a weight, both time x unit."""
    if name in ("subway", "crossings"):
        df = _filter(load(name), day_type, hours)
        days = {"all": 7, "weekday": 5, "weekend": 2}[day_type]
        m = df.groupby(["week", "unit"])["value"].sum().unstack() / days
        return m, m
    if name == "taxi_speeds":
        df = load(name)
        # Trip files are monthly: the last week can be cut short by the end of the last file.
        last_day = df["month"].max() + pd.offsets.MonthEnd(0)
        df = df[df["week"] + pd.Timedelta(days=6) <= last_day]
        df = df[df["week"] >= df["month"].min()]
        return _speed_matrix(_filter(df, day_type, hours), "week")
    if name == "bus_speeds":
        return _speed_matrix(_filter(load(name), day_type, hours), "month")
    if name == "subway_system":
        df = load("national_transit")
        df["unit"] = df["ntd_id"].astype(str) + "-" + df["mode"]
        m = df.groupby(["month", "unit"])["value"].sum().unstack()
        return m, m
    raise KeyError(name)


def _drop_reason(col: pd.Series, volume: float, name: str) -> str | None:
    cfg = config()
    if col.isna().any():
        return "missing periods"
    if (col < cfg["min_dip"] * col.median()).sum() > cfg["max_dip_periods"]:
        return "long service disruption"
    if volume < outcome(name)["min_baseline"]:
        return "too little volume"
    if (col <= 0).any():
        return "zero periods"
    return None


def build_panel(
    name: str,
    control: str | None = None,
    *,
    treated: str | None = None,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
    day_type: str = "all",
    hours: str = "all",
    weighting: str = "volume",
) -> Panel:
    """Balanced panel for one outcome and comparison group.

    The same exclusion rule applies to treated and comparison units, and the reasons are kept in
    `excluded` so the dashboard and the results can show them.
    """
    spec, cfg = outcome(name), config()
    units, group_of = _group_masks(name)
    start = start or cfg["windows"]["holdout"][0]
    m, vol = _matrix(name, day_type, hours)
    keep = masks(m.index, (start, end))
    m, vol = m[keep], vol[keep]

    base_rows = masks(m.index, (start, cfg["treatment_start"]))
    # Weights may only use untreated periods.
    base = vol[base_rows].mean() if base_rows.any() else vol.mean()
    groups, excluded = [], {}
    for g in (treated or spec["treated"], control or spec["primary_control"]):
        kept = []
        for unit in units.index[group_of[g]]:
            reason = (
                _drop_reason(m[unit], base[unit], name) if unit in m else "not in the outcome data"
            )
            if reason:
                excluded[unit] = reason
            else:
                kept.append(unit)
        if not kept:
            raise ValueError(f"No usable units in group '{g}' for this window")
        groups.append(kept)
    tr, co = groups
    y = np.log(m[tr + co].astype(float))
    w = base[tr + co].astype(float) if weighting == "volume" else pd.Series(1.0, index=tr + co)
    return Panel(y, tr, co, w, units["name"].to_dict(), excluded)
