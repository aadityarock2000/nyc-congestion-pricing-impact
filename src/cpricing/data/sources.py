"""One fetch function per public source. Each returns a small, tidy aggregate."""

from __future__ import annotations

import tempfile
from pathlib import Path

import duckdb
import pandas as pd
import requests

from . import socrata
from .calendar import band_of, band_sql, is_weekend, week_of
from .socrata import NY, US

DATASETS = {
    "subway_2020_2024": (NY, "wujg-7c2s"),
    "subway_2025_on": (NY, "5wq4-mkjj"),
    "stations": (NY, "5f5g-n3cz"),
    "subway_od_2024": (NY, "jsu2-fbtj"),
    "crossings": (NY, "ebfx-2m7v"),
    "zone_entries": (NY, "t6yz-b64h"),
    "bus_speeds": (NY, "r6db-kkzj"),
    "taxi_zones_cbd": (NY, "yfdc-w5jh"),
    "ntd_monthly": (US, "8bui-9xvu"),
}
TLC_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{month}.parquet"
TLC_ZONES = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"


def _q(name: str, **clauses) -> pd.DataFrame:
    domain, dataset = DATASETS[name]
    return socrata.query(domain, dataset, **clauses)


def _weekly(df: pd.DataFrame, unit: str) -> pd.DataFrame:
    """Collapse day rows to unit x week x day type x hour band, dropping unfinished weeks."""
    df["date"] = pd.to_datetime(df["date"])
    df["week"] = week_of(df["date"]).to_numpy()
    df = df[df["week"] + pd.Timedelta(days=6) <= df["date"].max()].copy()
    df["weekend"] = is_weekend(df["date"]).to_numpy()
    out = df.groupby([unit, "week", "weekend", "band"], as_index=False)["value"].sum()
    return out.rename(columns={unit: "unit"})


# --- subway ---


def subway(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Entries by station complex for days in [start, end)."""
    split = pd.Timestamp("2025-01-01")
    parts = []
    for name, lo, hi in (
        ("subway_2020_2024", start, min(end, split)),
        ("subway_2025_on", max(start, split), end),
    ):
        if lo >= hi:
            continue
        band = f"case({band_sql('date_extract_hh(transit_timestamp)')})"
        parts.append(
            _q(
                name,
                select="date_trunc_ymd(transit_timestamp) as date, station_complex_id as unit, "
                f"{band} as band, sum(ridership) as value",
                where=f"transit_timestamp >= '{lo:%Y-%m-%d}' and transit_timestamp < "
                f"'{hi:%Y-%m-%d}' and transit_mode = 'subway'",
                group="date, unit, band",
            )
        )
    df = pd.concat(parts, ignore_index=True)
    df["unit"] = df["unit"].astype(str)
    df["band"] = df["band"].astype(int)
    return _weekly(df, "unit")


def stations() -> pd.DataFrame:
    """Station complexes with the MTA's own flag for being inside the pricing zone."""
    s = _q("stations")
    s["cbd"] = s["cbd"].astype(str).str.lower().eq("true")
    s["unit"] = s["complex_id"].astype(int).astype(str)
    s = s.rename(
        columns={
            "display_name": "name",
            "daytime_routes": "routes",
            "latitude": "lat",
            "longitude": "lon",
        }
    )
    s = s[s["borough"].ne("SI") | s["name"].str.contains("St George|Tompkinsville")]
    return s[["unit", "name", "borough", "cbd", "routes", "lat", "lon"]].reset_index(drop=True)


def subway_od() -> pd.DataFrame:
    """Average-weekday origin-destination flows, October 2024 (before the toll)."""
    parts = []
    for day in ("Tuesday", "Wednesday", "Thursday"):
        parts.append(
            _q(
                "subway_od_2024",
                select="origin_station_complex_id as origin, destination_station_complex_id as "
                "destination, sum(estimated_average_ridership) as riders",
                where=f"month = '10' and day_of_week = '{day}'",
                group="origin, destination",
                timeout=300,
            )
        )
    df = pd.concat(parts).groupby(["origin", "destination"], as_index=False)["riders"].sum()
    df["riders"] /= len(parts)
    return df.astype({"origin": str, "destination": str})


# --- bridges and tunnels ---


def crossings(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Vehicles by MTA bridge or tunnel, both directions, for days in [start, end)."""
    df = _q(
        "crossings",
        select="date, facility, hour, sum(traffic_count) as value",
        where=f"date >= '{start:%Y-%m-%d}' and date < '{end:%Y-%m-%d}'",
        group="date, facility, hour",
    )
    df["band"] = band_of(df["hour"])
    # The RFK bridge is one structure reported as two toll plazas.
    df["unit"] = df["facility"].str.replace(r" (Bronx|Manhattan)$", "", regex=True)
    return _weekly(df, "unit")


def zone_entries() -> pd.DataFrame:
    """Daily vehicle entries to the zone. Descriptive only: counting began with the toll."""
    df = _q(
        "zone_entries",
        select="toll_date as date, detection_group as gate, sum(crz_entries) as entries",
        group="date, gate",
    )
    df["date"] = pd.to_datetime(df["date"])
    return df


# --- speeds ---


def bus_speeds(first_year: int = 2023) -> pd.DataFrame:
    """Miles and hours by route, split into road inside and outside the zone. Monthly."""
    parts = [  # one request per half year: large responses from the portal tend to stall
        _q(
            "bus_speeds",
            select="month, route_id, route_type, cbd_relation, day_type, hour_of_day as hour, "
            "sum(sum_mileage) as miles, sum(sum_time) as hours",
            where="route_type in('Local', 'Limited', 'SBS') and "
            f"month >= '{lo:%Y-%m-%d}' and month < '{lo + pd.DateOffset(months=6):%Y-%m-%d}'",
            group="month, route_id, route_type, cbd_relation, day_type, hour",
        )
        for lo in pd.date_range(f"{first_year}-01-01", pd.Timestamp.now(), freq="6MS")
    ]
    df = pd.concat([p for p in parts if len(p)], ignore_index=True)
    df["month"] = pd.to_datetime(df["month"])
    df["weekend"] = ~df["day_type"].str.lower().str.startswith("weekday")
    df["band"] = band_of(df["hour"])
    df["inside"] = df["cbd_relation"].eq("CBD")
    df["unit"] = df["route_id"] + df["inside"].map({True: " (in zone)", False: " (outside)"})
    keys = ["unit", "route_id", "inside", "month", "weekend", "band"]
    return df.groupby(keys, as_index=False)[["miles", "hours"]].sum()


def taxi_zones() -> pd.DataFrame:
    ids = set(_q("taxi_zones_cbd", select="taxi_zone")["taxi_zone"].astype(int))
    z = pd.read_csv(TLC_ZONES)
    z.columns = [c.lower() for c in z.columns]
    z = z.rename(columns={"locationid": "unit", "zone": "name"})
    z["cbd"] = z["unit"].isin(ids)
    z["unit"] = z["unit"].astype(str)
    return z[["unit", "name", "borough", "cbd"]]


TLC_SQL = """
with t as (
  select r.PULocationID as unit,
         r.pickup_datetime::date as date,
         hour(r.pickup_datetime) as hh,
         r.trip_miles as miles,
         r.trip_time / 3600.0 as hours
  from read_parquet('{path}') r
  join zones p on p.id = r.PULocationID
  join zones d on d.id = r.DOLocationID
  where p.cbd = d.cbd and p.borough = d.borough
    and r.trip_miles between 0.3 and 5
    and r.trip_time between 120 and 7200
    and coalesce(r.shared_match_flag, 'N') <> 'Y'
    and date_trunc('month', r.pickup_datetime) = date '{month}-01'
)
select unit, date - dayofweek(date)::int as week, dayofweek(date) in (0, 6) as weekend,
       case when hh >= 21 then 21 when hh >= 16 then 16 when hh >= 9 then 9
            when hh >= 5 then 5 else 0 end as band,
       sum(miles) as miles, sum(hours) as hours, count(*) as trips
from t
where miles / hours between 1 and 60
group by all
"""


def tlc_month_available(month: str) -> bool:
    return requests.head(TLC_URL.format(month=month), timeout=60).status_code == 200


def tlc_speeds(month: str, zones: pd.DataFrame) -> pd.DataFrame:
    """Uber/Lyft trips for one month, reduced to miles and hours per pickup zone and week.

    Only short trips that start and end on the same side of the zone boundary and in the same
    borough are kept, so each trip is driven almost entirely under one treatment status.
    """
    con = duckdb.connect()
    con.register("zones", zones.assign(id=zones["unit"].astype(int))[["id", "cbd", "borough"]])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "trips.parquet"
        with requests.get(TLC_URL.format(month=month), stream=True, timeout=120) as r:
            r.raise_for_status()
            with path.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        df = con.execute(TLC_SQL.format(path=path, month=month)).df()
    df["unit"] = df["unit"].astype(str)
    df["week"] = pd.to_datetime(df["week"])
    df["month"] = pd.Timestamp(f"{month}-01")  # weeks can straddle two monthly files
    return df


# --- other cities ---


def national_transit(start: pd.Timestamp) -> pd.DataFrame:
    """Monthly unlinked passenger trips for US rail systems (National Transit Database)."""
    df = _q(
        "ntd_monthly",
        select="date as month, ntd_id, agency, mode, uza_name, sum(upt) as value",
        where=f"date >= '{start:%Y-%m-%d}' and mode in('HR', 'LR', 'CR') and upt > 0",
        group="month, ntd_id, agency, mode, uza_name",
    )
    df["month"] = pd.to_datetime(df["month"])
    return df
