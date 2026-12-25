# Data sources

All sources are public and need no key. Coverage was checked in December 2026, before the design was fixed.

## Used

| Panel | Dataset | Coverage used | Notes |
|---|---|---|---|
| `subway` | [MTA Subway Hourly Ridership 2020-2024](https://data.ny.gov/d/wujg-7c2s) and [Beginning 2025](https://data.ny.gov/d/5wq4-mkjj) | Jan 2022 to Dec 2026 | Paid entries by station complex. Summed on the server to station, day and hour band. Weekly totals match the MTA's published daily totals to about 1% on average each quarter, including across the 2024/2025 switch. |
| `stations` | [MTA Subway Stations and Complexes](https://data.ny.gov/d/5f5g-n3cz) | Current | Includes the MTA's own flag for stations in the zone. |
| `stations.zone_share` | [Origin-Destination Ridership Estimate 2024](https://data.ny.gov/d/jsu2-fbtj) | Oct 2024, Tuesday to Thursday | Share of each station's riders heading into the zone. Modeled by the MTA from fare taps. Fixed before the toll. |
| `crossings` | [MTA Bridges and Tunnels Hourly Crossings](https://data.ny.gov/d/ebfx-2m7v) | Jan 2022 to Dec 2026 | Both directions, all vehicles. The two RFK Bridge plazas are combined. |
| `taxi_speeds` | [TLC High-Volume For-Hire Vehicle Trip Records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) | Jan 2023 to Oct 2026 | About 20 million trips a month. See filters below. |
| `taxi_zones` | [CBD Taxi Zones](https://data.ny.gov/d/yfdc-w5jh) and the TLC zone lookup | Current | Which taxi zones are in the pricing zone. |
| `bus_speeds` | [MTA Central Business District Bus Speeds](https://data.ny.gov/d/r6db-kkzj) | Jan 2023 to Nov 2026 | Miles and hours by route, split at the zone boundary. Local, limited and select bus routes. |
| `national_transit` | [National Transit Database, Complete Monthly Ridership](https://data.transportation.gov/d/8bui-9xvu) | Jan 2022 to Oct 2026 | Heavy, light and commuter rail. |
| `zone_entries` | [Congestion Relief Zone Vehicle Entries](https://data.ny.gov/d/t6yz-b64h) | Jan 5, 2025 on | Descriptive only. |

**Trip filters for `taxi_speeds`.** Kept: trips of 0.3 to 5 miles lasting 2 minutes to 2 hours, not shared, starting and ending in the same borough and on the same side of the zone boundary, with an average speed of 1 to 60 mph. Speed is total miles divided by total hours, so long trips count for more than short ones.

## Checked and rejected

| Dataset | Why not |
|---|---|
| Zone vehicle entries, as an outcome | Counting started on the day the toll did. With no "before" there is no causal estimate. |
| [NYC DOT Automated Traffic Volume Counts](https://data.cityofnewyork.us/d/7ym2-wayt) | Only 3 to 34 street segments a month since 2024, at changing locations. |
| [MTA CBD Taxi and For-Hire Speeds](https://data.ny.gov/d/6p29-6xqn) | Three areas only, and stops in August 2025. Used as an outside check instead. |
| [Vehicle Miles Traveled in the CBD](https://data.ny.gov/d/jbxx-kxff) | Starts in 2024 and has no comparison area outside the zone. |
| Port Authority crossings (Holland, Lincoln) | No hourly public series was found on the portals searched. This is a real gap: these are the main routes from New Jersey. |

## Known quirks

- Subway counts are paid entries, so a change in fare evasion looks like a change in ridership.
- Weeks run Sunday to Saturday because January 5, 2025 was a Sunday. No week mixes toll and no-toll days.
- Recent weeks are revised by the agencies. Each refresh downloads the last six weeks again.
- Trip files arrive about five weeks after month end, so speeds always lag the other panels.
