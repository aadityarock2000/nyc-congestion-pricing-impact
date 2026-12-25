"""Build and incrementally refresh the analysis panels in data/processed.

The committed parquet files are the single source for the analysis and the dashboard, so both run
without network access. A refresh only downloads what is new, plus a short overlap to pick up
revisions made by the agencies.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from ..paths import PROCESSED, RAW
from . import sources
from .calendar import week_of

log = logging.getLogger(__name__)

HISTORY_START = pd.Timestamp("2022-01-02")  # a Sunday
SPEEDS_START = "2023-01"
OVERLAP_WEEKS = 6
CHUNK_WEEKS = 4


def _path(name: str):
    return PROCESSED / f"{name}.parquet"


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(_path(name))


def _save(name: str, df: pd.DataFrame) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    for col in ("value", "miles", "hours"):
        if col in df:
            df[col] = df[col].astype(np.float32)
    if "band" in df:
        df["band"] = df["band"].astype(np.int8)
    df.to_parquet(_path(name), index=False, compression="zstd")
    log.info("%s: %d rows", name, len(df))


def _refresh_weekly(
    name: str, fetch: Callable, today: pd.Timestamp, workers: int, chunk_weeks: int = CHUNK_WEEKS
) -> None:
    old = load(name) if _path(name).exists() else None
    start = HISTORY_START
    if old is not None:
        start = max(start, old["week"].max() - pd.Timedelta(weeks=OVERLAP_WEEKS))
    edges = list(pd.date_range(start, today, freq=f"{7 * chunk_weeks}D"))
    ends = edges[1:] + [week_of([today]).iloc[0] + pd.Timedelta(weeks=1)]

    def cached(lo, hi):
        """During the first backfill, keep finished chunks so a dropped connection costs little."""
        path = RAW / name / f"{lo:%Y%m%d}_{hi:%Y%m%d}.parquet"
        if old is None and path.exists():
            return pd.read_parquet(path)
        part = fetch(lo, hi)
        if old is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            part.to_parquet(path)
        return part

    with ThreadPoolExecutor(workers) as pool:
        parts = list(pool.map(cached, edges, ends))
    new = pd.concat([p for p in parts if len(p)], ignore_index=True)
    if old is not None:
        if new["week"].max() < old["week"].max():
            raise RuntimeError(f"{name}: source now ends earlier than the stored panel")
        new = pd.concat([old[old["week"] < start], new], ignore_index=True)
    _save(name, new.sort_values(["unit", "week", "weekend", "band"]))


def refresh_subway(today):
    _refresh_weekly("subway", sources.subway, today, workers=4)


def refresh_crossings(today):
    _refresh_weekly("crossings", sources.crossings, today, workers=3, chunk_weeks=26)


def refresh_taxi_speeds(today, workers: int = 3):
    zones = sources.taxi_zones()
    _save("taxi_zones", zones)
    old = load("taxi_speeds") if _path("taxi_speeds").exists() else None
    have = set() if old is None else set(old["month"].dt.strftime("%Y-%m"))
    wanted = pd.period_range(SPEEDS_START, today.to_period("M"), freq="M").astype(str)
    todo = [m for m in wanted if m not in have and sources.tlc_month_available(m)]
    if not todo:
        return
    with ThreadPoolExecutor(workers) as pool:
        parts = list(pool.map(lambda m: sources.tlc_speeds(m, zones), todo))
    df = pd.concat(([old] if old is not None else []) + parts, ignore_index=True)
    _save("taxi_speeds", df.sort_values(["unit", "week", "weekend", "band", "month"]))


def refresh_stations(_today):
    """Station attributes plus zone exposure: the share of each station's riders bound for the zone.

    Exposure uses October 2024 flows only, so it is fixed before the toll and cannot itself be an
    outcome of the policy.
    """
    st = sources.stations()
    if _path("stations").exists():
        old = load("stations")[["unit", "zone_share"]]
    else:
        od = sources.subway_od()
        inside = set(st.loc[st["cbd"], "unit"])
        od["to_zone"] = od["riders"].where(od["destination"].isin(inside), 0.0)
        g = od.groupby("origin")[["to_zone", "riders"]].sum()
        old = (g["to_zone"] / g["riders"]).rename("zone_share").rename_axis("unit").reset_index()
    _save("stations", st.merge(old, on="unit", how="left"))


def refresh_bus_speeds(_today):
    _save("bus_speeds", sources.bus_speeds())


def refresh_national(_today):
    _save("national_transit", sources.national_transit(HISTORY_START))


def refresh_zone_entries(_today):
    _save("zone_entries", sources.zone_entries())


REFRESHERS = {
    "stations": refresh_stations,
    "subway": refresh_subway,
    "crossings": refresh_crossings,
    "bus_speeds": refresh_bus_speeds,
    "national_transit": refresh_national,
    "zone_entries": refresh_zone_entries,
    "taxi_speeds": refresh_taxi_speeds,
}


def refresh(names: list[str] | None = None, today: pd.Timestamp | None = None) -> None:
    today = today or pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
    for name in names or REFRESHERS:
        log.info("refreshing %s", name)
        REFRESHERS[name](today)
