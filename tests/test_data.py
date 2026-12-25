import pandas as pd
import pytest

from cpricing.config import config
from cpricing.data import build, socrata, sources
from cpricing.data.calendar import BANDS, band_of, is_toll_peak, week_of
from cpricing.panel import build_panel


def test_weeks_start_on_the_treatment_day():
    t0 = config()["treatment_start"]
    assert t0.day_name() == "Sunday"
    assert week_of(["2025-01-04", "2025-01-05", "2025-01-11"]).tolist() == [
        t0 - pd.Timedelta(days=7),
        t0,
        t0,
    ]


def test_bands_and_toll_hours():
    assert set(band_of(range(24))) == set(BANDS)
    assert band_of([4, 5, 8, 9, 20, 21, 23]).tolist() == [0, 5, 5, 9, 16, 21, 21]
    assert is_toll_peak([5, 5, 21], [False, True, False]).tolist() == [True, False, False]


class _Resp:
    def __init__(self, code, text):
        self.status_code, self.text = code, text


def test_query_retries_then_succeeds(monkeypatch):
    replies = [_Resp(503, "busy"), _Resp(200, "a\n1\n")]
    monkeypatch.setattr(socrata.requests, "get", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(socrata.time, "sleep", lambda s: None)
    assert socrata.query("d", "x").a.tolist() == [1]


def test_query_fails_fast_on_bad_request_and_truncation(monkeypatch):
    calls = []
    monkeypatch.setattr(
        socrata.requests, "get", lambda *a, **k: calls.append(1) or _Resp(400, "bad")
    )
    with pytest.raises(socrata.SocrataError):
        socrata.query("d", "x")
    assert len(calls) == 1
    monkeypatch.setattr(socrata.requests, "get", lambda *a, **k: _Resp(200, "a\n1\n2\n"))
    with pytest.raises(socrata.SocrataError, match="truncated"):
        socrata.query("d", "x", limit=2)


def test_unfinished_weeks_are_dropped():
    days = pd.date_range("2025-01-05", "2025-01-15")
    df = pd.DataFrame({"date": days, "unit": "a", "band": 0, "value": 1})
    out = sources._weekly(df, "unit")
    assert out["week"].unique().tolist() == [pd.Timestamp("2025-01-05")]
    assert out["value"].sum() == 7


def test_refresh_replaces_overlap_and_keeps_history(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "PROCESSED", tmp_path)
    monkeypatch.setattr(build, "RAW", tmp_path / "raw")

    def fetcher(level):
        def fetch(start, end):
            w = pd.date_range(start, end - pd.Timedelta(days=7), freq="7D")
            return pd.DataFrame(
                {"unit": "a", "week": w, "weekend": False, "band": 0, "value": level}
            )

        return fetch

    build._refresh_weekly("x", fetcher(1.0), pd.Timestamp("2023-01-04"), 2)
    first = build.load("x")
    build._refresh_weekly("x", fetcher(2.0), pd.Timestamp("2023-02-08"), 2)
    second = build.load("x")
    assert not second.duplicated(["unit", "week"]).any()
    assert second["week"].diff().dropna().eq(pd.Timedelta(days=7)).all()
    revised_from = first["week"].max() - pd.Timedelta(weeks=build.OVERLAP_WEEKS)
    assert second.loc[second["week"] < revised_from, "value"].eq(1).all()
    assert second.loc[second["week"] >= revised_from, "value"].eq(2).all()


@pytest.mark.parametrize(
    "name", ["subway", "crossings", "taxi_speeds", "bus_speeds", "subway_system"]
)
def test_real_panels_are_balanced_and_disjoint(has_data, name):
    for control in config()["outcomes"][name]["controls"]:
        p = build_panel(name, control)
        assert not set(p.treated) & set(p.controls)
        assert p.y.notna().all().all()
        assert (p.weights > 0).all()


def test_zone_assignment_on_known_places(has_data):
    s = build.load("stations").set_index("name")
    inside = {
        n: bool(s.loc[s.index.str.startswith(n), "cbd"].iloc[0])
        for n in ("Times Sq-42 St", "Fulton St", "86 St", "Coney Island")
    }
    assert inside == {
        "Times Sq-42 St": True,
        "Fulton St": True,
        "86 St": False,
        "Coney Island": False,
    }
