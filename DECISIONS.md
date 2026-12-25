# Design decisions

Each entry gives the choice, the alternatives, and what the choice costs. Numbers are from data through early December 2026.

**Contents:** [Question and data](#question-and-data) · [Comparison groups](#comparison-groups) · [Estimation](#estimation) · [Uncertainty](#uncertainty) · [Checks](#checks) · [Engineering](#engineering) · [What I would do next](#what-i-would-do-next)

## Question and data

### 1. Estimate the effect on each outcome separately
**Choice:** Five outcomes, five designs. No combined "impact score".
**Alternative:** One regression or one index.
**Why:** Each outcome has a different natural comparison group and fails in a different way. Subway fails its checks and bus speeds do not. An index would hide that.
**Cost:** Five outcomes give five chances of a false positive. A strict reader should ask for p-values below 0.01 (0.05 divided by 5). Bus speeds pass at 0.008. Car speeds do not, at 0.017.

### 2. Baseline 2024, holdout 2023, headline window of 52 weeks
**Choice:** Compare the first 52 toll weeks with the 52 weeks before. Keep 2023 out of the difference-in-differences estimate and use it only to test the design. This was fixed before any estimate was run.
**Alternatives:** Use all of 2023 and 2024 as the baseline, or report the whole period since launch.
**Why:** A full year on each side balances the seasons. A holdout year gives an honest test, because the estimate never saw it. The nearest year is also the most relevant one.
**Cost:** One baseline year is noisier than two. The synthetic methods do use 2023, because they need a longer history to choose weights.

### 3. Weekly data, with weeks starting on Sunday
**Choice:** Sunday-to-Saturday weeks. Monthly where the source is monthly.
**Alternative:** Daily data.
**Why:** The toll began on a Sunday, so no week is half treated. Weekly totals remove day-of-week patterns.
**Cost:** No analysis of single days such as holidays or storms.

### 4. Logarithms, so effects are percentages
**Choice:** Model the log of each outcome.
**Why:** Times Square and a small Bronx station can share a growth rate. They cannot share an absolute change.
**Cost:** Parallel trends must hold in percentage terms. If it holds in riders instead, this model is wrong. The two assumptions cannot both be true in general.

### 5. Measure speed from raw trip records
**Choice:** Compute speeds from about 900 million Uber and Lyft trips.
**Alternative:** The MTA's published speed series.
**Why:** The published series has three areas and stops in August 2025. Trip records give about 200 taxi zones and stay current.
**Cost:** Trips by two companies are not all traffic. Drivers may also have changed which trips they accept, because the toll adds a fee per trip. Restricting to short trips of 0.3 to 5 miles limits this but does not remove it.

### 6. Keep only trips on one side of the boundary
**Choice:** Drop trips that cross the zone boundary.
**Why:** A trip from Harlem to SoHo is partly treated. Dropping it keeps the treatment clean.
**Cost:** The trips most directly affected by the toll are not studied. The estimate is about driving *within* the zone.

## Comparison groups

### 7. Subway: compare with stations that send few riders into the zone
**Choice:** Use 2024 origin-destination data to rank outside stations by the share of riders heading into the zone. The main comparison group is the lower half.
**Alternative:** All stations outside the zone.
**Why:** This is the central problem of the study. Someone who gives up driving to Midtown boards the subway *at home*. If the toll works, comparison stations gain riders too, and the difference shrinks. Low-exposure stations are the least affected.
**Cost:** The contamination is reduced, not removed. These stations still send up to 39% of their riders into the zone. They are also further out and less like Midtown, which makes parallel trends less believable. In the end this second problem dominated.

### 8. Tunnels: compare with bridges that do not touch Manhattan
**Choice:** Five bridges. The Henry Hudson and RFK bridges are left out of the main group.
**Why:** Drivers avoiding the zone may divert onto those two. Counting them as controls would treat diverted traffic as normal growth.
**Cost:** Five controls is very few. With all seven bridges the estimate is nearly the same (−2.5% against −2.6%) and its interval excludes zero. The main result remains the pre-chosen group, which just misses.

### 9. Car speeds: compare with the outer boroughs, not upper Manhattan
**Choice:** Brooklyn, Queens and the Bronx.
**Why:** Upper Manhattan looks more like the zone, but it is next door. Fewer cars heading downtown can speed it up as well.
**Cost:** The outer boroughs have different streets. The choice matters: against upper Manhattan, difference-in-differences finds +3.0%, but synthetic control finds −0.2%. Parts of Brooklyn and Queens near the East River bridges may be affected too, and synthetic control leans on exactly those (Greenpoint, Brooklyn Heights).

### 10. Other cities: tried, reported, not relied on
**Choice:** Compare total New York subway trips with 21 US rail systems.
**Why:** It is the only design here that spillovers within New York cannot contaminate.
**Cost:** It cannot answer the question. The interval runs from about −24% to +23%, because cities differ far more than the effect we seek. It stays in the results because leaving out a failed design would be selective reporting.

### 11. Drop units with broken data, by one rule for both groups
**Choice:** Exclude units with missing periods, more than three periods below 30% of their median, or very low volume. The dashboard lists every excluded unit.
**Why:** The Rockaway stations closed for months in 2025, and several G line stations closed in summer 2024. Neither has anything to do with the toll.
**Cost:** The rule looks at the period after the toll. If the toll itself caused a closure, dropping it would bias the result. That seems very unlikely here.

## Estimation

### 12. Difference-in-differences as the main method
**Choice:** The headline is difference-in-differences. Synthetic control and synthetic difference-in-differences are cross-checks.
**Why:** It is the simplest, its key assumption can be drawn on a chart, and its intervals could be tested by simulation.
**Cost:** It relies on parallel trends. Where that fails, the headline is weak, and the verdict says so.

### 13. Match calendar months unit by unit
**Choice:** Compare January 2025 with January 2024 at the same station, and so on.
**Alternative:** Compare plain before and after averages.
**Why:** The zone has its own seasons: December crowds, quiet Augusts. Without matching, the first six months would be compared with a whole year.
**Cost:** Slightly noisier. Without matching, the estimates barely move but the intervals are often much wider (car speeds: −1.9% to +5.7%).

### 14. Adjust for seasons before fitting synthetic weights
**Choice:** Remove each unit's calendar pattern, learned from the years before the toll only.
**Why:** The first version skipped this. Its weights mostly tried to match December, and the methods disagreed on car speeds (+1.3% and +3.9%). After the change all three gave 2.1% to 2.7%. This change was made after seeing results, so it deserves suspicion. The argument for it is that it uses no data from after the toll.
**Cost:** With only two years of history, some of the pattern being removed is noise.

### 15. Synthetic control on shape, not level
**Choice:** Match how the zone moved, allowing a constant gap in level.
**Why:** No mix of Bronx streets is as slow as Midtown. Matching levels is impossible; matching movements is not.
**Cost:** It gives up the original method's claim to match everything, and is closer to a weighted difference-in-differences.

### 16. Busy units count for more
**Choice:** Weight units by their volume before the toll.
**Why:** The question is about riders and vehicles, not about the average station.
**Cost:** Large stations dominate. With equal weights the results are similar for car speeds (+2.0%), larger for buses (+2.8%), and more negative for subway (−3.3%).

## Uncertainty

### 17. Intervals count two kinds of error
**Choice:** Add the variance across units and the variance over time of shocks shared by the whole zone.
**Alternative:** Cluster by unit, which is the usual default.
**Why:** All treated stations sit in one small area. A storm or a return-to-office rule hits them together, so 64 stations are not 64 independent pieces of evidence. In simulations with strong shared shocks, nominal 95% intervals clustered by unit covered the truth only 34 to 53% of the time.
**Cost:** Wider intervals. They are still not perfect: coverage ranged from 96% with no shared shocks to 86% with strong ones. Treat them as slightly too narrow. [`tests/test_estimators.py`](tests/test_estimators.py) keeps this check.

### 18. Few treated units borrow variance from the controls
**Choice:** With fewer than ten units in either group, pool the variance across both.
**Why:** Two tunnels cannot reveal their own spread.
**Cost:** Assumes the tunnels are about as noisy as the bridges.

### 19. Placebo-based intervals for the synthetic methods
**Choice:** Pretend random comparison units were treated, see how large the fake effects are, then add the over-time error. Use a t distribution with as many degrees of freedom as there are independent controls.
**Cost:** With five bridges, the smallest possible placebo p-value is 1 in 6. That is why synthetic control cannot reach significance for tunnels, whatever the data say.

## Checks

### 20. A fake toll one year early
**Choice:** Run the same estimator on 2024 against 2023.
**Why:** It tests the whole design at once and returns a number in the same units as the result.
**Result:** Subway +5.8%, a clear failure. The others range from −1.1% to +0.4%.
**Cost:** Passing does not prove the trends would have stayed parallel in 2025. A test on noisy data can also pass because it is weak, which is the case for other US cities.

### 21. Subtracting the drift is a check, not the headline
**Choice:** Report "minus pre-toll drift" separately.
**Why:** It assumes last year's drift would have continued. For subway that gives −6.8%, which would mean the toll drove riders away. The event study shows the drift had already flattened by late 2023, so that assumption is not credible.

### 22. Verdicts come from a rule
**Choice:** "Supported", "suggestive" and "inconclusive" are computed in [`study.py`](src/cpricing/study.py) and tested.
**Why:** It stops the wording drifting toward the more exciting answer. Tunnel traffic feels like a real effect, and the rule still says inconclusive.
**Cost:** Rules have edges. An interval ending at +0.1% and one ending at −0.1% get different labels, and are nearly the same evidence.

## Engineering

### 23. Aggregate on the server, commit the small result
**Choice:** Ask the portal for daily sums and commit about 10 MB of parquet files.
**Alternative:** Store raw data, or download it each time.
**Why:** Anyone can clone the repo and run the dashboard in a minute, offline.
**Cost:** The git history grows by a few megabytes a month. After a year or two, move the panels to release files or object storage.

### 24. Write the estimators rather than import them
**Choice:** Use numpy for the methods and check them against known answers: a textbook regression in statsmodels, and simulated data with a known effect.
**Alternative:** Packages such as `pyfixest`, `pysyncon` or `causalimpact`.
**Why:** One set of windows, weights and error calculations across all methods, fast enough for a live dashboard, and useful for learning.
**Cost:** More code to maintain, and no outside users finding bugs. Checking synthetic control against a published package is a good next step.

### 25. MLflow with a local database
**Choice:** One parent run per analysis with a child run per outcome, stored in SQLite. Each monthly job downloads the history saved by the previous one, adds to it, and saves it again as an artifact.
**Alternative:** A hosted tracking server.
**Why:** Free, with nothing to operate.
**Cost:** GitHub deletes artifacts after 90 days, so if the job fails for three months the history is lost. For durable history, set `MLFLOW_TRACKING_URI` to a hosted server.

### 26. Monthly refresh on the 15th
**Why:** The slowest source, trip records, takes about five weeks. Refreshing weekly would add commits without adding information.

## What I would do next

1. **Settle the subway question.** Look for fare evasion data by borough, or a count that does not depend on payment. Or compare trips by origin and destination, so that trips into the zone are compared with other trips from the *same* station.
2. **Add New Jersey.** Port Authority crossings would show the largest group of affected drivers.
3. **Add bikes and crashes.** Both have long public histories by location.
4. **Check the synthetic methods** against a published package.
5. **Formal sensitivity analysis** with the full Rambachan and Roth method, instead of the simple version here.
