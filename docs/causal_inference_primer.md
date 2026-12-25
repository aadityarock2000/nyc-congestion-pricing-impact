# Causal inference, worked through with congestion pricing

This is an introduction for someone who knows basic statistics and is new to causal inference. Every method is explained with this project's own numbers (data through early December 2026).

1. [The problem](#1-the-problem)
2. [Difference-in-differences](#2-difference-in-differences)
3. [Parallel trends and the event study](#3-parallel-trends-and-the-event-study)
4. [Placebo tests](#4-placebo-tests)
5. [Synthetic control](#5-synthetic-control)
6. [Synthetic difference-in-differences](#6-synthetic-difference-in-differences)
7. [Confidence intervals](#7-confidence-intervals)
8. [Spillovers](#8-spillovers)
9. [Sensitivity: how wrong can we be?](#9-sensitivity-how-wrong-can-we-be)
10. [Interview questions this project prepares you for](#10-interview-questions-this-project-prepares-you-for)

## 1. The problem

Uber and Lyft trips inside the zone averaged 7.85 mph in 2024 and 7.90 mph in the first toll year. Did the toll add 0.05 mph?

We cannot tell from those two numbers. Speeds also depend on weather, roadworks, and how many people work in offices. What we want is this:

> effect = what happened with the toll − what *would have* happened without it

The second term is called the **counterfactual**. Nobody ever observes it. Every method below is a different way to estimate it, and every method needs an assumption that cannot be fully proven.

In an A/B test, randomization provides the counterfactual: the control group shows what would have happened. New York did not flip a coin, so we have to find a believable control group and then test how believable it is.

**Three terms used throughout:**
- **Treated units:** the ones the policy hit. Here, places inside the zone.
- **Control units** (or comparison units): places it did not hit.
- **Average treatment effect on the treated (ATT):** the average effect on the places that were treated. That is what this project estimates. It says nothing about what a toll would do in Queens.

## 2. Difference-in-differences

**The idea.** See how the control group changed, assume the zone would have changed by the same percentage, and call the rest the effect.

**With our numbers.** Average speed on short Uber and Lyft trips:

| | 2024 | First toll year | Change |
|---|---|---|---|
| Inside the zone | 7.845 mph | 7.901 mph | **+0.7%** |
| Outer boroughs | 10.437 mph | 10.322 mph | **−1.1%** |
| Difference | | | **+1.8%** |

Speeds in the zone barely moved. But traffic elsewhere got slower. If the zone had followed the same path, it would have slowed to about 7.76 mph. It came in at 7.90, about 1.8% faster.

That is the whole method: one difference over time, one difference between groups. The first removes anything fixed about a place, such as Midtown always being slow. The second removes anything that hit everyone, such as a snowy winter.

**From 1.8% to 2.1%.** The published estimate also compares each month with the same month a year earlier, place by place. That handles the fact that December in Midtown is not like December in the Bronx. The 95% interval is +0.4% to +3.8%.

**The regression version.** You will often see this written as

```
log(speed) = place effects + week effects + effect × (in zone and after the toll) + error
```

and called two-way fixed effects. With one start date and a balanced panel, it gives exactly the same answer as the table. [`test_did_equals_twfe_regression`](../tests/test_estimators.py) checks that to ten decimal places.

**A trap to know about.** When units start treatment at *different* times, that regression can give badly wrong answers, because it uses already-treated units as controls. The toll started everywhere at once, so the problem does not arise here. If it did, look at Callaway and Sant'Anna (2021).

## 3. Parallel trends and the event study

Difference-in-differences rests on one assumption:

> **Parallel trends:** without the toll, the zone and its comparison group would have changed by the same percentage.

The groups do not have to be at the same *level*. Midtown can always be slower. They only have to *move* together.

This is about a world we never see, so it cannot be proven. We can check whether the groups moved together *before* the toll. If they did not, there is little reason to think they would have afterwards.

**An event study** draws that check. It plots the gap between the zone and its comparison group for every quarter, relative to 2024.

![Event studies](img/event_studies.png)

How to read it:
- **Left of the shaded area (2023):** should be near zero. This is the evidence for parallel trends.
- **Shaded area (2024):** zero by construction. It tells you nothing.
- **Right of the dashed line:** the estimated effect in each quarter.

**Bus speeds (bottom right)** look reasonable. One dot in early 2023 is above zero, the rest are close, and there is a step up when the toll starts.

**Uber and Lyft speeds (bottom left)** are less clean. The first half of 2023 sits 1 to 2% above zero, then the gap settles. That is one reason this result is called fragile.

**Subway (top left) fails.** The dots climb from −11% to about zero during 2023. Zone stations were growing much faster than outer stations, long before any toll. After January 2025 the gap falls, then rises again. Any single number taken from this chart depends on which period you pick.

This is the most useful picture in the project. The subway estimate on its own, −1.4%, looks like a normal result. Only the event study shows that it should not be trusted.

## 4. Placebo tests

**The idea.** Run the analysis where you know the answer is zero. If it finds an effect, the method is finding something other than the policy.

**A placebo in time.** Pretend the toll started in January 2024. Compare 2024 with 2023, using exactly the same code.

| Outcome | Fake toll, 2024 | Real toll, 2025 |
|---|---|---|
| Subway entries | **+5.8%** | −1.4% |
| Tunnel traffic | −1.1% | −2.6% |
| Uber and Lyft speeds | −0.8% | +2.1% |
| Bus speeds | −0.4% | +1.7% |

For subway, the fake toll has a bigger "effect" than the real one. If someone had run this study in 2024, they would have announced that a policy that did not exist raised ridership by 6%.

**A placebo in space.** Pretend a random set of Brooklyn and Queens zones was treated instead. Do it 200 times. If the real estimate looks like the fake ones, it is probably noise. For car speeds, none of the 200 fake effects was as large as the real one. The synthetic control method uses this idea to get its p-values.

**What passing means.** It means we failed to find a problem. A noisy design can pass because it could not detect a problem either. The comparison with other US cities passes its placebo test (+0.4%) and is still useless, because its interval runs from −24% to +23%.

## 5. Synthetic control

**The idea.** Instead of treating every control unit alike, build a *custom* control: a weighted mix chosen because it moved the way the treated group did before the policy.

**With our numbers.** For the two tunnels, the best mix was:

| Bridge | Weight |
|---|---|
| Cross Bay | 53% |
| Bronx-Whitestone | 31% |
| Verrazzano-Narrows | 14% |
| Throgs Neck | 2% |

This "synthetic tunnel" followed the real ones through 2023 and 2024. After the toll, real traffic fell 2.9% below it. Difference-in-differences gave 2.6%, so the two agree.

The weights are never negative and add up to one. The counterfactual is always an average of real places, never an extrapolation beyond them.

**What it buys you.** It does not need *every* control to share the zone's trend. It needs *some mix* of them to.

**Where it can fail:**
- **Too many controls, too little history.** For buses there are 218 candidate routes and only 24 months. With that much choice, some mix will fit the past almost perfectly by luck. The pre-toll fit here is nearly exact, which is a warning, not a triumph.
- **Contaminated donors.** For car speeds, the mix leans on Greenpoint and Brooklyn Heights, close to the bridges into Manhattan. If the toll sped up traffic there too, the effect is understated.
- **Few donors, weak inference.** With five bridges, the smallest p-value possible is 1 in 6. No data could make that result "significant".

## 6. Synthetic difference-in-differences

This method (Arkhangelsky and co-authors, 2021) combines the two. It picks weights for control *units*, as synthetic control does. It also picks weights for *time periods*, giving more weight to past periods that look like the period after the policy. Then it runs a difference-in-differences with both sets of weights.

It spreads weight across many controls instead of a few. For car speeds, synthetic control used 7 taxi zones, while this method used all 164. That makes it less exposed to one odd neighborhood.

**Why run all three?** They fail for different reasons. When they agree, the result does not depend on one method's assumption. When they disagree, you have learned something:

| | Difference-in-differences | Synthetic control | Synthetic DiD |
|---|---|---|---|
| Tunnel traffic | −2.6% | −2.9% | −2.9% |
| Uber and Lyft speeds | +2.1% | +2.5% | +2.7% |
| Bus speeds | +1.7% | +0.7% | +0.9% |
| Subway entries | −1.4% | +2.6% | +0.8% |

Subway changes sign depending on the method. That alone is enough to stop you quoting a number.

Agreement is not proof, though. All three use the same data and the same city. A problem they share, such as spillovers, would fool all of them together.

## 7. Confidence intervals

A 95% interval should contain the true effect 95% of the time. In policy studies it often does not, and the usual reason is **counting the same evidence many times**.

We have 64 subway stations in the zone and 52 weeks of data. That looks like thousands of data points. But a snowstorm hits all 64 stations at once, and a crowded week is followed by another crowded week. The real amount of independent evidence is far smaller.

This project adds up two sources of error:

1. **Across places:** do different stations tell the same story?
2. **Over time:** how much does the gap wobble from week to week on its own?

For car speeds, the second is about five times larger than the first (0.83 against 0.17 percentage points). Reporting only the first would have produced a very narrow, very wrong interval.

**How do we know the intervals work?** We tested them on made-up data where the true effect is known. Create 400 fake cities with a true effect of 5%, estimate it each time, and count how often the interval contains 5%.

| Zone-wide shocks | Clustering by place only | This project |
|---|---|---|
| None | 96% | 96% |
| Mild | 78% | 90% |
| Moderate | 53% | 87% |
| Strong | 34% | 86% |

The first version of the code covered only 71 to 86% when shocks were present. The simulation caught it. The current version is better, though still not 95% in the hard cases, so treat the intervals as slightly too narrow.

**Two reading mistakes to avoid:**
- *"The interval includes zero, so there was no effect."* No. Tunnel traffic runs from −5.2% to +0.1%. A 5% drop fits the data just as well as no change.
- *"It excludes zero, so the effect is real."* Only if the assumptions hold. An interval measures noise. It does not measure bias.

## 8. Spillovers

Most methods assume that treating one unit does not affect another. The formal name is **SUTVA**, the stable unit treatment value assumption.

Congestion pricing breaks it. Take someone in Astoria who used to drive to Midtown and now takes the subway. In the morning they enter at *Astoria*, which is a control station. In the evening they enter in *Midtown*, a treated one. Both rise by one. The difference between them is zero, although the toll changed that person's behavior completely.

**What we did about it:**
- Used 2024 trip data to measure how many of each station's riders head into the zone, then compared against the stations with the fewest.
- Compared high-exposure outside stations with low-exposure ones. If spillovers were large, the first group should have grown more. The estimate is −0.6%, with an interval from −3.5% to +2.4%, so it neither shows spillovers nor rules them out.
- Compared New York with other cities, which spillovers cannot reach. That was too noisy to help.

You have probably met this problem in A/B tests. In a marketplace, discounts for some riders use up drivers that the control group needed. It is the same issue, and the usual fix is similar too: randomize whole cities or time blocks instead of people.

## 9. Sensitivity: how wrong can we be?

Parallel trends is never exactly true. A more useful question is how badly it would have to fail before the conclusion changes.

The fake-toll test provides a yardstick. Bus speeds drifted 0.4% in a year with no toll. Suppose the hidden bias in 2025 was up to *M* times that:

- **Buses:** the interval still excludes zero up to M = 1.3. The bias would have to be larger than anything seen the year before.
- **Uber and Lyft speeds:** only up to M = 0.5. That is fragile. The drift did run in the opposite direction, so if it continued, the true effect would be larger (+2.9%) rather than smaller. But that is an argument, not a guarantee.

This is a simple version of a method by Rambachan and Roth (2023), worth reading once the basics are comfortable.

## 10. Interview questions this project prepares you for

**"Subway ridership rose 7% after the toll. What do you tell the mayor?"**
Ask what would have happened anyway. Stations outside the zone rose more. Zone stations were already on a different path in 2024. And falling fare evasion raises paid entries without adding riders. I would say the data does not show how much of the 7% is due to the toll.

**"Your pre-trends fail. What now?"**
Do not hide it. Try a comparison group with a better reason to be similar. Try a method that needs less, such as synthetic control. Measure how much the conclusion depends on the violation. If nothing works, report that the question is not answerable with this data. That is what happened with subway.

**"Why not use 64 stations × 365 days as your sample size?"**
Because shocks are shared across stations and last over time. Show the simulation: the usual intervals covered the truth as little as 34% of the time.

**"When would you choose synthetic control over difference-in-differences?"**
When there are few treated units, a long history, and no single control that trends the same way. Avoid it when history is short and donors are many, because it will fit noise.

**"What would make you more confident?"**
Something the toll predicts but other explanations do not. For example, a larger effect in peak hours, when the toll is higher. Here car speeds rose 1.8% in weekday peak hours and 1.8% overnight, when the toll is 75% lower. That does not support the simple story, and it is worth saying so.

## Further reading

- Cunningham, [*Causal Inference: The Mixtape*](https://mixtape.scunning.com). Free, friendly, with code.
- Huntington-Klein, [*The Effect*](https://theeffectbook.net). Free, and the best on intuition.
- Abadie (2021), "Using Synthetic Controls: Feasibility, Data Requirements, and Methodological Aspects".
- Arkhangelsky et al. (2021), "Synthetic Difference-in-Differences".
- Bertrand, Duflo and Mullainathan (2004), "How Much Should We Trust Differences-in-Differences Estimates?" The classic paper on intervals that are too narrow.
- Rambachan and Roth (2023), "A More Credible Approach to Parallel Trends".
