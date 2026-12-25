import pytest
from conftest import BASE, POST, simulate

from cpricing import report, study
from cpricing.estimators import did


def _est(effect, half):
    e = did(simulate(), BASE, POST)
    e.effect, e.lo, e.hi = effect, effect - half, effect + half
    return e


@pytest.mark.parametrize(
    "main, others, adjusted, expected",
    [
        ((0.05, 0.01), [(0.04, 0.01)], (0.03, 0.01), "supported"),
        ((0.05, 0.01), [(0.04, 0.01)], (0.03, 0.05), "suggestive"),
        ((0.05, 0.06), [(0.04, 0.01)], (0.03, 0.05), "suggestive"),
        ((0.05, 0.01), [(-0.04, 0.01)], (0.03, 0.01), "inconclusive"),
        ((0.05, 0.06), [(0.04, 0.05)], (0.03, 0.05), "inconclusive"),
    ],
)
def test_verdict_rule(main, others, adjusted, expected):
    label, _ = study.verdict(_est(*main), [_est(*o) for o in others], _est(*adjusted))
    assert label == expected


def test_readme_block_is_replaced_in_place(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    readme = tmp_path / "README.md"
    readme.write_text(f"intro\n{report.START}\nold\n{report.END}\noutro\n")
    s = {
        "label": "X",
        "effect_pct": 1.0,
        "ci_pct": [-1.0, 3.0],
        "placebo_year_pct": 0.1,
        "by_method_pct": {"sc": 1.0, "sdid": 1.0},
        "verdict": "inconclusive",
        "data_through": "2025-12-28",
    }
    report.update_readme({"x": s})
    text = readme.read_text()
    assert text.startswith("intro") and text.endswith("outro\n")
    assert "old" not in text and "+1.0%" in text


def test_pipeline_runs_on_the_smallest_real_panel(has_data):
    r = study.run_outcome("crossings")
    assert {"main", "placebo_year", "drift_adjusted", "window"} <= set(r.estimates["check"])
    assert r.summary["ci_pct"][0] < r.summary["effect_pct"] < r.summary["ci_pct"][1]
    assert set(r.series["method"]) == {"did", "sc", "sdid"}
