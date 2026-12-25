"""Difference-in-differences and event study with calendar-month matching.

For every unit, each post-period value is compared with the same unit's average in the same
calendar month of the baseline year. Averaging gives one before/after change per unit. The DiD
estimate is the treated-minus-control difference in those changes. With one common start date this
is the classic DiD, plus unit-by-month fixed effects that remove differences in seasonality
(Times Square and Far Rockaway do not have the same December).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..panel import Panel, season
from ..windows import masks
from .base import Estimate


def seasonal_base(y: pd.DataFrame, baseline: np.ndarray, months: np.ndarray, seasonal: bool):
    """Expected no-change level for every period: baseline mean, by calendar month if possible."""
    if not seasonal:
        return pd.DataFrame(
            np.tile(y[baseline].mean().to_numpy(), (len(y), 1)), index=y.index, columns=y.columns
        )
    by_month = y[baseline].groupby(months[baseline]).mean()
    return pd.DataFrame(by_month.reindex(months).to_numpy(), index=y.index, columns=y.columns)


def can_match_seasons(index, baseline_window, post_window) -> bool:
    s = season(index)
    return set(s[masks(index, post_window)]) <= set(s[masks(index, baseline_window)])


def unit_changes(panel: Panel, baseline, post, seasonal: bool = True) -> pd.Series:
    """Average change per unit between the baseline and the post window (log points)."""
    b, p = masks(panel.y.index, baseline), masks(panel.y.index, post)
    if b.sum() < 2 or p.sum() < 1:
        raise ValueError("The date window needs baseline and post periods")
    dev = panel.y - seasonal_base(panel.y, b, season(panel.y.index), seasonal)
    return dev[p].mean()


FEW_TREATED = 10


def _difference(d: pd.Series, panel: Panel) -> tuple[float, float, float]:
    """Difference in weighted mean changes, its variance across units, and degrees of freedom.

    With many treated units this is the usual cluster-robust (Welch) comparison. With few, two
    tunnels cannot reveal their own variance, so it is borrowed from the comparison units, in the
    spirit of Donald and Lang (2007) and Conley and Taber (2011).
    """
    means, resid, w2, ns = [], [], [], []
    for units in (panel.treated, panel.controls):
        x, w = d[units].to_numpy(), panel.weights[units].to_numpy()
        w = w / w.sum()
        means.append(float(w @ x))
        resid.append(x - means[-1])
        w2.append(w**2)
        ns.append(len(x))
    effect = means[0] - means[1]
    if min(ns) < FEW_TREATED:
        dof = max(sum(ns) - 2, 1)
        s2 = sum(float(r @ r) for r in resid) / dof
        return effect, s2 * float(w2[0].sum() + w2[1].sum()), dof
    n_eff = [1 / w.sum() for w in w2]
    v = [float(w @ r**2) * n / (n - 1) for w, r, n in zip(w2, resid, n_eff, strict=True)]
    total = sum(v)
    dof = total**2 / sum(vi**2 / (n - 1) for vi, n in zip(v, n_eff, strict=True)) if total else 1e6
    return effect, total, dof


def long_run_variance(resid: np.ndarray, lags: int, df_correction: float = 1.0) -> float:
    """Newey-West variance: allows shocks that last for up to `lags` periods."""
    e = np.asarray(resid)
    out = float(e @ e)
    for k in range(1, min(lags, len(e) - 1) + 1):
        out += 2 * (1 - k / (lags + 1)) * float(e[k:] @ e[:-k])
    return max(out / len(e), 0.0) * df_correction


def combined_df(*parts: tuple[float, float]) -> float:
    """Satterthwaite degrees of freedom for a sum of (variance, df) pairs."""
    total = sum(v for v, _ in parts)
    return total**2 / sum(v**2 / df for v, df in parts) if total > 0 else 1e6


def persistent_variance(resid: np.ndarray, lags: int, dof: int) -> tuple[float, float]:
    """Long-run variance for short, persistent series, and its effective degrees of freedom.

    Newey-West is biased down when shocks last for weeks and the series is short. An AR(1) with
    the Kendall small-sample correction handles that case, so the larger of the two is used.
    """
    e = np.asarray(resid)
    n = len(e)
    nw = long_run_variance(e, lags, n / dof)
    if e @ e < 1e-18:
        return 0.0, float(dof)
    rho = float(e[1:] @ e[:-1]) / float(e[:-1] @ e[:-1])
    rho = float(np.clip(rho + (1 + 3 * rho) / dof, 0, 0.95))
    innovation = float(np.sum((e[1:] - rho * e[:-1]) ** 2)) / max(dof - 1, 1)
    return max(nw, innovation / (1 - rho) ** 2), max(dof * (1 - rho) / (1 + rho), 1.0)


def _gap_lrv(panel: Panel, baseline, post, seasonal: bool) -> tuple[float, float]:
    """Long-run variance from shocks shared by the whole treated group, read off the gap over time.

    Clustering by unit misses a shock that hits every in-zone unit at once (a storm, an office
    policy). The week-to-week wobble of the treated-minus-control gap shows how big those are.
    Every period up to the end of the post window is used, with a separate mean for each year, so
    neither the effect nor slow drift counts as wobble.
    """
    gap = panel.gap()
    b, p = masks(gap.index, baseline), masks(gap.index, post)
    until = np.arange(len(gap)) <= np.flatnonzero(p).max()
    months = season(gap.index)[until]
    g = gap.to_numpy()[until]
    n = np.arange(len(g))
    per_year = panel.periods_per_year
    start_b, start_p = np.flatnonzero(b).min(), np.flatnonzero(p).min()
    block = np.where(n >= start_p, 1 + (n - start_p) // per_year, (n - start_b) // (10 * per_year))
    block = np.where(n < start_b, -1 - (start_b - 1 - n) // per_year, block)
    cols = [(block == k).astype(float) for k in np.unique(block)]
    if seasonal:
        # Smooth waves rather than 12 dummies: dummies would soak up month-long shocks and make
        # the gap look calmer than it is.
        for k in (1, 2):
            angle = 2 * np.pi * k * months / 12
            cols += [np.cos(angle), np.sin(angle)]
    x = np.column_stack(cols)
    beta, _, rank, _ = np.linalg.lstsq(x, g, rcond=None)
    return persistent_variance(g - x @ beta, 12 if per_year == 52 else 3, max(len(g) - rank, 1))


def did(panel: Panel, baseline, post, *, seasonal: bool = True, **_) -> Estimate:
    """DiD with a conservative two-way interval: across-unit plus over-time uncertainty."""
    seasonal = seasonal and can_match_seasons(panel.y.index, baseline, post)
    d = unit_changes(panel, baseline, post, seasonal)
    effect, v_unit, df = _difference(d, panel)
    n_b, n_p = masks(panel.y.index, baseline).sum(), masks(panel.y.index, post).sum()
    lrv, df_time = _gap_lrv(panel, baseline, post, seasonal)
    v_time = lrv * (1 / n_b + 1 / n_p)
    se = float(np.sqrt(v_unit + v_time))
    df = combined_df((v_unit, df), (v_time, df_time))
    crit = stats.t.ppf(0.975, df)
    base = seasonal_base(panel.y, masks(panel.y.index, baseline), season(panel.y.index), seasonal)
    adj = Panel(base, panel.treated, panel.controls, panel.weights, panel.names)
    control_move = panel.group_mean(panel.controls) - adj.group_mean(panel.controls)
    return Estimate(
        "did",
        effect,
        effect - crit * se,
        effect + crit * se,
        se,
        float(2 * stats.t.sf(abs(effect) / se, df)) if se > 0 else 0.0,
        len(panel.treated),
        len(panel.controls),
        actual=panel.group_mean(panel.treated),
        counterfactual=adj.group_mean(panel.treated) + control_move,
        details={
            "se_units": float(np.sqrt(v_unit)),
            "se_time": float(np.sqrt(v_time)),
            "df": float(df),
            "seasonal": bool(seasonal),
            "unit_changes": d,
        },
    )


def drift_adjusted(panel: Panel, holdout, baseline, post, years_ahead: float = 1.0) -> Estimate:
    """DiD minus the drift measured in the holdout year (assumes that drift would have continued).

    Computed on per-unit double differences, so the baseline year's noise, which enters both
    steps, is counted correctly.
    """
    k = years_ahead
    d = unit_changes(panel, baseline, post) - k * unit_changes(panel, holdout, baseline)
    effect, v_unit, df = _difference(d, panel)
    n_h, n_b, n_p = (masks(panel.y.index, w).sum() for w in (holdout, baseline, post))
    lrv, df_time = _gap_lrv(panel, baseline, post, True)
    v_time = lrv * (1 / n_p + (1 + k) ** 2 / n_b + k**2 / n_h)
    se = float(np.sqrt(v_unit + v_time))
    df = combined_df((v_unit, df), (v_time, df_time))
    crit = stats.t.ppf(0.975, df)
    return Estimate(
        "did_drift_adjusted",
        effect,
        effect - crit * se,
        effect + crit * se,
        se,
        float(2 * stats.t.sf(abs(effect) / se, df)),
        len(panel.treated),
        len(panel.controls),
    )


def event_study(panel: Panel, baseline, *, seasonal: bool = True, freq: str = "Q") -> pd.DataFrame:
    """Treated-minus-control gap by quarter (or month), relative to the baseline year.

    Baseline quarters are zero on average by construction. The informative pre-period evidence is
    the holdout year before the baseline, which the estimate never uses.
    """
    idx = panel.y.index
    b = masks(idx, baseline)
    months = season(idx)
    seasonal = seasonal and set(months) <= set(months[b])
    dev = panel.y - seasonal_base(panel.y, b, months, seasonal)
    mid = idx + pd.Timedelta(days=3 if panel.periods_per_year == 52 else 0)
    period = mid.to_period(freq)
    lags = 6 if panel.periods_per_year == 52 else 1
    gap = Panel(dev, panel.treated, panel.controls, panel.weights, panel.names).gap()
    resid = (gap - gap.groupby(period).transform("mean")).to_numpy()
    n_periods = period.nunique()
    lrv = long_run_variance(resid, lags, len(gap) / max(len(gap) - n_periods, 1))
    rows = []
    for q, block in dev.groupby(period):
        eff, v_unit, df = _difference(block.mean(), panel)
        se = np.sqrt(v_unit + lrv / len(block))
        crit = stats.t.ppf(0.975, min(df, 1e6))
        rows.append(
            {"period": q.start_time, "effect": eff, "lo": eff - crit * se, "hi": eff + crit * se}
        )
    return pd.DataFrame(rows)
