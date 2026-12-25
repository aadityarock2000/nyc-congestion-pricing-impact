"""Synthetic control and synthetic difference-in-differences.

Both build a weighted mix of comparison units that tracked the treated group before the toll.
Weights are non-negative and sum to one, so the counterfactual never extrapolates.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import combinations
from math import comb

import numpy as np
import pandas as pd
from scipy import stats

from ..panel import Panel, season
from ..windows import masks
from .base import Estimate
from .did import persistent_variance


def project_simplex(v: np.ndarray) -> np.ndarray:
    u = np.sort(v)[::-1]
    css = np.cumsum(u) - 1
    rho = np.nonzero(u - css / np.arange(1, len(v) + 1) > 0)[0][-1]
    return np.maximum(v - css[rho] / (rho + 1), 0)


def simplex_least_squares(
    a: np.ndarray, b: np.ndarray, ridge: float = 0.0, iters: int = 1500, tol: float = 1e-6
) -> np.ndarray:
    """min over the simplex of |b - a w|^2 + ridge |w|^2, by accelerated projected gradient."""
    n = a.shape[1]
    gram = a.T @ a + ridge * np.eye(n)
    target = a.T @ b
    step = 1 / max(np.linalg.eigvalsh(gram)[-1], 1e-12)
    w = z = np.full(n, 1 / n)
    t = 1.0
    for _ in range(iters):
        new = project_simplex(z - step * (gram @ z - target))
        t_new = (1 + np.sqrt(1 + 4 * t * t)) / 2
        if (z - new) @ (new - w) > 0:  # restart momentum when it points uphill
            t_new, z = 1.0, new
        else:
            z = new + (t - 1) / t_new * (new - w)
        if np.abs(new - w).max() < tol:
            w = new
            break
        w, t = new, t_new
    return w


def _demean(x: np.ndarray) -> np.ndarray:
    return x - x.mean(axis=0)


def _sc_fit(target: np.ndarray, donors: np.ndarray, pre: np.ndarray, post: np.ndarray, _n: int):
    """Demeaned synthetic control: match the shape of the pre-period path, not its level."""
    w = simplex_least_squares(_demean(donors[pre]), _demean(target[pre]))
    gap = target - donors @ w
    gap = gap - gap[pre].mean()
    rmspe = float(np.sqrt(np.mean(gap[pre] ** 2)))
    return float(gap[post].mean()), {"weights": w, "gap": gap, "pre_rmspe": rmspe}


def _sdid_fit(target: np.ndarray, donors: np.ndarray, pre: np.ndarray, post: np.ndarray, n_tr: int):
    """Arkhangelsky et al. (2021): unit weights, time weights, then a weighted DiD."""
    yp = donors[pre]
    noise = np.diff(yp, axis=0).std(ddof=1)
    zeta = (n_tr * post.sum()) ** 0.25 * noise
    omega = simplex_least_squares(_demean(yp), _demean(target[pre]), ridge=zeta**2 * pre.sum())
    lam = simplex_least_squares(
        _demean(yp.T), _demean(donors[post].mean(axis=0)), ridge=(1e-6 * noise) ** 2 * len(omega)
    )
    gap = target - donors @ omega
    gap = gap - lam @ gap[pre]
    rmspe = float(np.sqrt(np.mean((gap[pre] - gap[pre].mean()) ** 2)))
    return float(gap[post].mean()), {
        "weights": omega,
        "time_weights": lam,
        "gap": gap,
        "pre_rmspe": rmspe,
    }


def remove_seasonality(y: pd.DataFrame, pre: np.ndarray) -> pd.DataFrame:
    """Subtract each unit's calendar-month pattern, learned from pre-toll years only.

    Year averages are removed first so that growth is not mistaken for seasonality. Without this
    step the weights mostly try to match December, and the methods disagree with each other.
    """
    months = season(y.index)
    n = pre.sum()
    per_year = 52 if (y.index[1] - y.index[0]).days < 10 else 12
    if n < 1.9 * per_year or not set(months) <= set(months[pre]):
        return y  # fewer than two pre-toll years cannot separate season from trend
    block = (np.arange(n)[::-1] // per_year)[::-1]  # 0 is the last pre-toll year
    full = block < n // per_year if n >= 2 * per_year else np.ones(n, bool)
    within = y[pre] - y[pre].groupby(block).transform("mean")
    pattern = within[full].groupby(months[pre][full]).mean()
    pattern -= pattern.mean()
    return y - pattern.reindex(months).to_numpy()


def _placebo_groups(n_controls: int, size: int, draws: int, rng) -> list[np.ndarray]:
    if comb(n_controls, size) <= draws:
        return [np.array(c) for c in combinations(range(n_controls), size)]
    return [rng.choice(n_controls, size, replace=False) for _ in range(draws)]


def _run(
    method: str,
    fit,
    panel: Panel,
    baseline,
    post,
    draws: int = 200,
    seed: int = 20250105,
    pre_start: pd.Timestamp | None = None,
    **_,
) -> Estimate:
    idx = panel.y.index
    post_m = masks(idx, post)
    # Weights use every period before the toll window, including the year before the baseline.
    pre_m = masks(idx, (pre_start or idx[0], baseline[1]))
    if pre_m.sum() < 8 or not post_m.any():
        raise ValueError("Synthetic methods need at least 8 pre-period observations")
    if len(panel.controls) < 3:
        raise ValueError("Synthetic methods need at least 3 comparison units")
    adjusted = remove_seasonality(panel.y, pre_m)
    panel = replace(panel, y=adjusted)
    target = panel.group_mean(panel.treated).to_numpy()
    donors = panel.y[panel.controls].to_numpy()
    effect, info = fit(target, donors, pre_m, post_m, len(panel.treated))

    # Placebo inference: pretend random comparison groups were treated and re-estimate.
    rng = np.random.default_rng(seed)
    nc = len(panel.controls)
    size = max(1, min(len(panel.treated), nc // 3))
    w = panel.weights[panel.controls].to_numpy()
    placebo, ratios = [], []
    for g in _placebo_groups(nc, size, draws, rng):
        rest = np.setdiff1d(np.arange(nc), g)
        fake = donors[:, g] @ (w[g] / w[g].sum())
        eff, extra = fit(fake, donors[:, rest], pre_m, post_m, size)
        placebo.append(eff)
        ratios.append(_ratio(extra, post_m))
    placebo = np.array(placebo)
    # Placebos capture unit-level noise around zero. They cannot capture a shock that hits only
    # the zone, so the over-time wobble of the pre-toll gap is added, as in the DiD.
    v_unit = float(np.mean(placebo**2))
    lags = 12 if panel.periods_per_year == 52 else 3
    pre_gap = info["gap"][pre_m] - info["gap"][pre_m].mean()
    lrv, _ = persistent_variance(pre_gap, lags, len(pre_gap) - 1)
    v_time = lrv * (1 / pre_m.sum() + 1 / post_m.sum())
    se = float(np.sqrt(v_unit + v_time))
    crit = stats.t.ppf(0.975, nc - 1)  # only as many independent placebos as donors
    ratio = _ratio(info, post_m)
    p = (1 + np.sum(np.abs(placebo) >= abs(effect))) / (1 + len(placebo))
    return Estimate(
        method,
        effect,
        effect - crit * se,
        effect + crit * se,
        se,
        float(p),
        len(panel.treated),
        nc,
        actual=pd.Series(target, idx),
        counterfactual=pd.Series(target - info["gap"], idx),
        details={
            "weights": pd.Series(info["weights"], panel.controls).sort_values(ascending=False),
            "se_units": float(np.sqrt(v_unit)),
            "se_time": float(np.sqrt(v_time)),
            "pre_rmspe": info["pre_rmspe"],
            "placebo_effects": placebo,
            "p_rmspe_ratio": (1 + int(np.sum(np.array(ratios) >= ratio))) / (1 + len(ratios)),
        },
    )


def _ratio(info: dict, post: np.ndarray) -> float:
    return float(np.sqrt(np.mean(info["gap"][post] ** 2)) / max(info["pre_rmspe"], 1e-9))


def synthetic_control(panel: Panel, baseline, post, **kw) -> Estimate:
    return _run("sc", _sc_fit, panel, baseline, post, **kw)


def sdid(panel: Panel, baseline, post, **kw) -> Estimate:
    return _run("sdid", _sdid_fit, panel, baseline, post, **kw)
