import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf
from conftest import BASE, HOLD, POST, simulate

from cpricing.estimators import METHODS, did, drift_adjusted, event_study
from cpricing.estimators.did import long_run_variance
from cpricing.estimators.robustness import drift_sensitivity, leave_one_out, placebo_year
from cpricing.estimators.synth import project_simplex, simplex_least_squares


@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("effect", [0.0, 0.05])
def test_recovers_known_effect(method, effect):
    e = METHODS[method][1](simulate(effect), BASE, POST, draws=40)
    assert e.effect == pytest.approx(effect, abs=0.015)
    assert e.lo < effect < e.hi
    assert (e.lo > 0) == (effect > 0)


def test_did_equals_twfe_regression():
    """Without season matching the estimator is exactly the textbook two-way fixed effects DiD."""
    p = simulate(n_tr=5, n_co=10)
    y = p.y[(p.y.index >= BASE[0])]
    long = y.stack().rename("y").rename_axis(["t", "u"]).reset_index()
    long["d"] = (long.u.isin(p.treated) & (long.t >= POST[0])).astype(int)
    fit = smf.ols("y ~ d + C(u) + C(t)", long).fit()
    assert did(p, BASE, POST, seasonal=False).effect == pytest.approx(fit.params["d"], abs=1e-10)


def test_did_interval_coverage_with_zone_wide_shocks():
    """Shocks shared by all treated units are what naive unit clustering misses."""
    cover, naive = [], []
    for seed in range(120):
        e = did(simulate(0.05, shared=0.02, seed=seed), BASE, POST)
        cover.append(e.lo < 0.05 < e.hi)
        naive.append(abs(e.effect - 0.05) < 1.99 * e.details["se_units"])
    assert np.mean(cover) >= 0.85
    assert np.mean(naive) < 0.65  # what clustering by unit alone would deliver


def test_seasonality_is_removed_when_window_is_partial():
    half = (POST[0], pd.Timestamp("2025-07-06"))
    p = simulate(0.05, seasonal=0.3)
    assert did(p, BASE, half).effect == pytest.approx(0.05, abs=0.02)
    assert abs(did(p, BASE, half, seasonal=False).effect - 0.05) > 0.02


def test_drift_is_detected_and_adjusted():
    p = simulate(0.0, trend=0.04)
    e, placebo = did(p, BASE, POST), placebo_year(p, did, HOLD, BASE)
    assert e.lo > 0  # the naive estimate is fooled
    assert placebo.lo > 0  # the fake year reveals why
    adj = drift_adjusted(p, HOLD, BASE, POST)
    assert adj.lo < 0 < adj.hi
    assert drift_sensitivity(e, placebo)["breakdown_m"] < 1


def test_placebo_year_never_sees_treated_data():
    p = simulate(0.05)
    q = simulate(0.05)
    q.y.loc[q.y.index >= POST[0]] += 5
    a, b = (placebo_year(x, did, HOLD, BASE).effect for x in (p, q))
    assert a == b


def test_event_study_is_flat_before_and_shifts_after():
    ev = event_study(simulate(0.05), BASE)
    before, after = ev[ev.period.dt.year < 2025], ev[ev.period.dt.year >= 2025]
    assert before.effect.abs().max() < 0.02
    assert after.effect.min() > 0.03


def test_few_treated_units_borrow_variance():
    one = did(simulate(0.05, n_tr=1, n_co=20), BASE, POST)
    many = did(simulate(0.05, n_tr=20, n_co=20), BASE, POST)
    assert one.details["se_units"] > 2 * many.details["se_units"]


def test_simplex_projection_and_fit():
    w = project_simplex(np.array([0.9, 0.8, -3.0]))
    assert w.sum() == pytest.approx(1) and (w >= 0).all()
    rng = np.random.default_rng(1)
    a = rng.normal(size=(80, 6))
    truth = np.array([0.6, 0.4, 0, 0, 0, 0])
    assert simplex_least_squares(a, a @ truth) == pytest.approx(truth, abs=1e-3)


def test_long_run_variance_grows_with_autocorrelation():
    rng = np.random.default_rng(2)
    white = rng.normal(size=4000)
    ar = np.zeros(4000)
    for i in range(1, 4000):
        ar[i] = 0.8 * ar[i - 1] + white[i]
    assert long_run_variance(white, 12) == pytest.approx(1, abs=0.2)
    assert long_run_variance(ar, 12) > 2 * ar.var()


def test_leave_one_out_covers_every_control():
    p = simulate(n_tr=3, n_co=8)
    assert set(leave_one_out(p, BASE, POST)["dropped"]) == set(p.controls)
