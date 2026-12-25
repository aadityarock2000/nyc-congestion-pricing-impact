"""Run the full study: every outcome, comparison group, method and robustness check."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import config, outcome
from .estimators import METHODS, Estimate, did, drift_adjusted, event_study
from .estimators.robustness import drift_sensitivity, leave_one_out, placebo_year
from .panel import build_panel
from .paths import RESULTS

log = logging.getLogger(__name__)

# Units outside the zone that could be affected indirectly, against units that should not be.
SPILLOVERS = {
    "subway": ("high_exposure", "low_exposure", "Outside stations with many zone-bound riders"),
    "taxi_speeds": ("upper_manhattan", "outer_boroughs", "Speeds in Manhattan above 60th St"),
}


@dataclass
class OutcomeResult:
    name: str
    summary: dict
    estimates: pd.DataFrame
    event: pd.DataFrame
    series: pd.DataFrame
    weights: pd.DataFrame
    loo: pd.DataFrame
    params: dict = field(default_factory=dict)


def verdict(main: Estimate, others: list[Estimate], adjusted: Estimate) -> tuple[str, str]:
    """A fixed rule, so the wording cannot drift toward the answer we would like.

    supported:    interval excludes zero, all methods agree on the sign, and the result survives
                  subtracting the holdout-year drift.
    suggestive:   all methods and the drift-adjusted estimate agree on the sign, and at least one
                  method's interval excludes zero.
    inconclusive: anything else.
    """
    excl = [e.lo > 0 or e.hi < 0 for e in (main, *others)]
    signs = {np.sign(e.effect) for e in (main, *others, adjusted)}
    if len(signs) == 1 and excl[0] and (adjusted.lo > 0 or adjusted.hi < 0):
        return "supported", "Interval excludes zero, methods agree, survives the drift check"
    if len(signs) == 1 and any(excl):
        return "suggestive", "Methods agree on direction, but not every check excludes zero"
    return "inconclusive", "Methods or checks disagree, or the interval is too wide"


def run_outcome(name: str, methods: tuple[str, ...] = tuple(METHODS)) -> OutcomeResult:
    cfg, spec = config(), outcome(name)
    w = cfg["windows"]
    base, hold, post = w["baseline"], w["holdout"], w["year_one"]
    kw = {"draws": cfg["placebo_draws"], "seed": cfg["seed"]}
    primary = spec["primary_control"]
    rows: list[dict] = []

    def add(e: Estimate, check: str, control: str = primary, window: str = "year_one"):
        rows.append(
            {"outcome": name, "check": check, "control": control, "window": window, **e.row()}
        )
        return e

    # Every comparison group with every method, on the headline window.
    kept = {}
    for control in spec["controls"]:
        panel = build_panel(name, control)
        for m in methods:
            kept[control, m] = add(METHODS[m][1](panel, base, post, **kw), "main", control)
        add(placebo_year(panel, did, hold, base), "placebo_year", control, "baseline")
        add(drift_adjusted(panel, hold, base, post), "drift_adjusted", control)

    panel = build_panel(name)
    main = kept[primary, "did"]
    placebo = placebo_year(panel, did, hold, base)
    adjusted = drift_adjusted(panel, hold, base, post)
    for window in ("first_half", "year_two"):
        add(did(panel, base, w[window]), "window", window=window)
    add(did(build_panel(name, weighting="equal"), base, post), "equal_weights")
    add(did(panel, base, post, seasonal=False), "no_season_matching")
    if name != "subway_system":
        for day_type, hours in (
            ("weekday", "toll_peak"),
            ("weekend", "toll_peak"),
            ("all", "overnight"),
        ):
            p = build_panel(name, day_type=day_type, hours=hours)
            add(did(p, base, post), f"time:{day_type}/{hours}")
    if name in SPILLOVERS:
        tr, co, _ = SPILLOVERS[name]
        p = build_panel(name, co, treated=tr)
        add(did(p, base, post), "spillover", f"{tr} vs {co}")
        add(placebo_year(p, did, hold, base), "spillover_placebo", f"{tr} vs {co}", "baseline")

    sens = drift_sensitivity(main, placebo)
    others = [kept[primary, m] for m in methods if m != "did"]
    label, why = verdict(main, others, adjusted)
    lo, hi = main.pct_ci
    summary = {
        "label": spec["label"],
        "verdict": label,
        "verdict_reason": why,
        "effect_pct": main.pct,
        "ci_pct": [lo, hi],
        "p_value": main.p_value,
        "se_units": main.details["se_units"],
        "se_time": main.details["se_time"],
        "by_method_pct": {m: kept[primary, m].pct for m in methods},
        "placebo_year_pct": placebo.pct,
        "drift_adjusted_pct": adjusted.pct,
        "breakdown_m": sens["breakdown_m"],
        "n_treated": main.n_treated,
        "n_control": main.n_control,
        "n_excluded": len(panel.excluded),
        "data_through": str(panel.y.index.max().date()),
    }
    series, weights = [], []
    for m in methods:
        e = kept[primary, m]
        series.append(
            pd.DataFrame(
                {
                    "outcome": name,
                    "method": m,
                    "date": e.actual.index,
                    "actual": np.exp(e.actual).to_numpy(),
                    "counterfactual": np.exp(e.counterfactual).to_numpy(),
                }
            )
        )
        if "weights" in e.details:
            top = e.details["weights"]
            top = top[top > 0.001]
            weights.append(
                pd.DataFrame(
                    {
                        "outcome": name,
                        "method": m,
                        "unit": top.index,
                        "name": [panel.names.get(u, u) for u in top.index],
                        "weight": top.to_numpy(),
                    }
                )
            )
    return OutcomeResult(
        name,
        summary,
        pd.DataFrame(rows),
        event_study(panel, base).assign(outcome=name),
        pd.concat(series),
        pd.concat(weights) if weights else pd.DataFrame(),
        leave_one_out(panel, base, post).assign(outcome=name),
        params={
            "control": primary,
            "treated": spec["treated"],
            "frequency": spec["frequency"],
            "baseline": f"{base[0]:%Y-%m-%d}/{base[1]:%Y-%m-%d}",
            "post": f"{post[0]:%Y-%m-%d}/{post[1]:%Y-%m-%d}",
            **kw,
        },
    )


def subway_riders_per_day(summary: dict) -> dict:
    """Translate the subway percentage into daily entries at in-zone stations."""
    cfg = config()["windows"]
    p = build_panel("subway")
    actual = np.exp(p.y[p.treated])
    in_window = (actual.index >= cfg["year_one"][0]) & (actual.index < cfg["year_one"][1])
    total = float(actual[in_window].sum(axis=1).mean())

    def extra(q):
        return total - total / (1 + q / 100)

    return {
        "actual_entries_per_day": total,
        "effect_entries_per_day": extra(summary["effect_pct"]),
        "ci": [extra(q) for q in summary["ci_pct"]],
    }


def save(results: list[OutcomeResult]) -> dict:
    RESULTS.mkdir(parents=True, exist_ok=True)
    for attr, fname in (
        ("estimates", "estimates"),
        ("event", "event_study"),
        ("series", "series"),
        ("weights", "synthetic_weights"),
        ("loo", "leave_one_out"),
    ):
        pd.concat([getattr(r, attr) for r in results]).to_csv(
            RESULTS / f"{fname}.csv", index=False, float_format="%.5f"
        )
    summary = {r.name: r.summary for r in results}
    if "subway" in summary:
        summary["subway"]["riders"] = subway_riders_per_day(summary["subway"])
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def run_all(names: list[str] | None = None) -> list[OutcomeResult]:
    out = []
    for name in names or config()["outcomes"]:
        log.info("estimating %s", name)
        out.append(run_outcome(name))
    return out
