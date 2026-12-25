"""Drive the real dashboard: change each control and check that the estimate follows."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def _metric(at, label="Estimated effect"):
    return next(m.value for m in at.metric if m.label == label)


@pytest.fixture
def app(has_data):
    at = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception
    outcome = next(s for s in at.selectbox if s.label == "Outcome")
    at = outcome.select("crossings").run()
    assert not at.exception
    return at


def test_each_control_changes_the_estimate(app):
    seen = [_metric(app)]
    at = next(s for s in app.selectbox if s.label == "Comparison group").select("all_other").run()
    seen.append(_metric(at))
    for method in ("sc", "sdid"):
        at = at.radio[0].set_value(method).run()
        assert not at.exception
        seen.append(_metric(at))
    slider = next(s for s in at.slider if s.label.startswith("Weeks after"))
    lo, hi = slider.value
    at = slider.set_value((lo, lo + (hi - lo) / 2)).run()
    assert not at.exception
    seen.append(_metric(at))
    assert all(a != b for a, b in zip(seen, seen[1:], strict=False)), seen


def test_impossible_window_warns_instead_of_crashing(app):
    slider = next(s for s in app.slider if s.label.startswith("Baseline"))
    lo, _ = slider.value
    at = slider.set_value((lo, lo)).run()
    assert not at.exception
    assert at.warning
