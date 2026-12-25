"""Dashboard: change the comparison group, dates and method, and watch the estimate move."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import charts

from cpricing.config import config
from cpricing.data.build import load
from cpricing.estimators import METHODS, did, event_study
from cpricing.estimators.robustness import drift_sensitivity, placebo_year
from cpricing.panel import build_panel
from cpricing.paths import RESULTS

st.set_page_config("NYC congestion pricing: what changed?", layout="wide")
CFG, W, T0 = config(), config()["windows"], config()["treatment_start"]
OUTCOMES = CFG["outcomes"]
METHOD_LABELS = {k: v[0] for k, v in METHODS.items()}
DAY_LABELS = {"all": "Every day", "weekday": "Weekdays", "weekend": "Weekends"}
HOUR_LABELS = {"all": "All hours", "toll_peak": "Peak toll hours", "overnight": "Overnight"}
VERDICT_ICON = {
    "supported": ":material/check_circle:",
    "suggestive": ":material/help:",
    "inconclusive": ":material/do_not_disturb_on:",
}


def signed(x: float) -> str:
    if round(x, 1) == 0:
        return "0.0%"
    return f"{x:+.1f}%".replace("-", "\u2212")


def interval(ci) -> str:
    return f"{signed(ci[0])} to {signed(ci[1])}"


@st.cache_data(show_spinner=False)
def get_results():
    return (
        json.loads((RESULTS / "summary.json").read_text()),
        pd.read_csv(RESULTS / "estimates.csv"),
    )


@st.cache_data(show_spinner="Building the panel", max_entries=40)
def get_panel(name, control, day_type, hours, weighting):
    return build_panel(name, control, day_type=day_type, hours=hours, weighting=weighting)


@st.cache_data(show_spinner="Estimating", max_entries=200)
def estimate(name, control, day_type, hours, weighting, method, baseline, post, seasonal):
    panel = get_panel(name, control, day_type, hours, weighting)
    return METHODS[method][1](panel, baseline, post, seasonal=seasonal, draws=80)


def show_estimate(
    name, spec, control, method, post_pick, base_pick, day_type, hours, equal, seasonal
):
    """Estimate one user-chosen setup and draw it."""
    baseline = tuple(pd.Timestamp(x) for x in base_pick)
    post = tuple(pd.Timestamp(x) for x in post_pick)
    weighting = "equal" if equal else "volume"
    try:
        args = (name, control, day_type, hours, weighting)
        panel = get_panel(*args)
        est = estimate(*args, method, baseline, post, seasonal)
    except ValueError as exc:
        st.warning(f"{exc}. Widen the dates or pick another comparison group.")
        return
    lo, hi = est.pct_ci
    a, b, c = st.columns(3)
    a.metric("Estimated effect", signed(est.pct))
    b.metric("95% interval", interval((lo, hi)))
    c.metric("Treated / comparison units", f"{est.n_treated} / {est.n_control}")
    if lo <= 0 <= hi:
        st.info("The interval includes zero: this setup cannot tell the effect from no change.")
    if method == "did" and seasonal and not est.details["seasonal"]:
        st.info(
            "The baseline does not cover the same calendar months, so months are not "
            "matched. Seasonal differences may leak into this estimate."
        )
    weekly = spec["frequency"] == "weekly"
    st.markdown("**Actual path and the estimated path without the toll**")
    st.plotly_chart(
        charts.path_chart(est.actual, est.counterfactual, baseline, T0, 4 if weekly else 1),
        width="stretch",
    )
    st.caption(
        ("Four-week moving average. " if weekly else "")
        + "Shaded: baseline. The two lines should overlap before the toll."
        + (" Lines are seasonally adjusted." if method != "did" else "")
    )
    st.markdown("**Gap between the zone and its comparison group, by quarter**")
    st.plotly_chart(charts.event_chart(event_study(panel, baseline), baseline, T0), width="stretch")
    st.caption(
        "Dots to the left of the shaded baseline should sit near zero. If they trend, "
        "the comparison group was already drifting away. Always difference-in-"
        "differences, whichever method is chosen above."
    )
    if "weights" in est.details:
        wts = est.details["weights"]
        wts = wts[wts > 0.005].head(15)
        with st.expander("Which comparison units make up the synthetic zone?"):
            st.dataframe(
                pd.DataFrame(
                    {
                        "Unit": [panel.names.get(u, u) for u in wts.index],
                        "Weight": wts.to_numpy(),
                    }
                ),
                hide_index=True,
                column_config={
                    "Weight": st.column_config.ProgressColumn(
                        format="percent", min_value=0, max_value=float(wts.max())
                    )
                },
            )
    if panel.excluded:
        with st.expander(f"{len(panel.excluded)} units left out"):
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Unit": panel.names.get(u, u), "Reason": r}
                        for u, r in panel.excluded.items()
                    ]
                ),
                hide_index=True,
            )


summary, table = get_results()
st.title("Did congestion pricing change how New York moves?")
st.write(
    "On January 5, 2025, New York began charging most drivers entering Manhattan below 60th St. "
    "This dashboard estimates what would have happened without the toll and compares it with what "
    "did happen."
)
overview, explore, checks, about = st.tabs(["Results", "Try your own", "Checks", "Data and limits"])

# --- Results ---
with overview:
    main = [o for o in OUTCOMES if o != "subway_system"]
    for col, name in zip(st.columns(len(main)), main, strict=True):
        s = summary[name]
        with col.container(border=True, height="stretch"):
            st.caption(s["label"])
            st.markdown(f"## {signed(s['effect_pct'])}")
            st.markdown(f"95% interval: {interval(s['ci_pct'])}")
            st.markdown(f"{VERDICT_ICON[s['verdict']]} **{s['verdict'].capitalize()}**")
    st.caption(
        "Effect in the first 52 weeks, against each outcome's main comparison group. "
        "Verdicts follow a fixed rule: 'supported' needs an interval that excludes zero, agreement "
        "between all three methods, and a result that survives subtracting the pre-toll drift."
    )
    st.subheader("Do different methods agree?")
    d = pd.concat(
        table[
            (table.outcome == o)
            & (table.check == "main")
            & (table.control == OUTCOMES[o]["primary_control"])
        ].assign(row=summary[o]["label"])
        for o in main
    )
    st.plotly_chart(charts.forest(d, METHOD_LABELS, charts.METHOD_COLORS), width="stretch")

    st.subheader("Does the effect last?")
    names = {"first_half": "First 6 months", "year_one": "First 52 weeks", "year_two": "Year two"}
    rows = []
    for o in main:
        t = table[
            (table.outcome == o)
            & (table.control == OUTCOMES[o]["primary_control"])
            & (table.method == "did")
            & table.check.isin(["main", "window"])
        ]
        t = t.set_index("window")
        rows.append(
            {"Outcome": summary[o]["label"]}
            | {
                label: f"{signed(t.loc[w, 'effect_pct'])}  "
                f"({interval((t.loc[w, 'ci_low_pct'], t.loc[w, 'ci_high_pct']))})"
                for w, label in names.items()
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Year two is weaker evidence. The longer the window, the more other things change.")

# --- Try your own ---
with explore:
    controls, output = st.columns([1, 2.6], gap="large")
    with controls:
        name = st.selectbox("Outcome", list(OUTCOMES), format_func=lambda o: OUTCOMES[o]["label"])
        spec = OUTCOMES[name]
        control = st.selectbox(
            "Comparison group",
            list(spec["controls"]),
            format_func=spec["controls"].get,
            key=f"control_{name}",
        )
        method = st.radio("Method", list(METHODS), format_func=METHOD_LABELS.get)
        last = get_panel(name, control, "all", "all", "volume").y.index.max()
        step = pd.Timedelta(days=7)
        post_end = (last + step).to_pydatetime()
        post_pick = st.slider(
            "Weeks after the toll to average",
            T0.to_pydatetime(),
            post_end,
            (T0.to_pydatetime(), min(W["year_one"][1].to_pydatetime(), post_end)),
            step=step.to_pytimedelta(),
            format="MMM D, YYYY",
            key=f"post_{name}",
        )
        base_pick = st.slider(
            "Baseline before the toll",
            W["holdout"][0].to_pydatetime(),
            T0.to_pydatetime(),
            tuple(x.to_pydatetime() for x in W["baseline"]),
            step=step.to_pytimedelta(),
            format="MMM D, YYYY",
            help="Synthetic methods also use every earlier period to choose their weights.",
        )
        hourly = name != "subway_system"
        day_type = st.selectbox(
            "Days", list(DAY_LABELS), format_func=DAY_LABELS.get, disabled=not hourly
        )
        hours = st.selectbox(
            "Hours", list(HOUR_LABELS), format_func=HOUR_LABELS.get, disabled=not hourly
        )
        if not hourly:
            day_type = hours = "all"
        equal = st.toggle("Count every unit equally", help="Default: busier units count for more.")
        seasonal = st.toggle(
            "Compare the same calendar months", value=True, disabled=method != "did"
        )
    with output:
        show_estimate(
            name, spec, control, method, post_pick, base_pick, day_type, hours, equal, seasonal
        )

# --- Checks ---
with checks:
    pick = st.selectbox(
        "Outcome", list(OUTCOMES), format_func=lambda o: OUTCOMES[o]["label"], key="check_outcome"
    )
    s, t = summary[pick], table[table.outcome == pick]
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("The same estimate, computed many ways")
        labels = {
            "drift_adjusted": "Minus pre-toll drift",
            "equal_weights": "Every unit counts equally",
            "no_season_matching": "Months not matched",
            "time:weekday/toll_peak": "Weekday peak hours",
            "time:weekend/toll_peak": "Weekend peak hours",
            "time:all/overnight": "Overnight",
            "spillover": "Spillover outside the zone",
        }
        prim = OUTCOMES[pick]["primary_control"]
        rows = []
        for _, r in t.iterrows():
            if r["check"] == "main" and r["method"] == "did":
                tag = "Main: " if r["control"] == prim else "Vs: "
                rows.append(r.to_dict() | {"row": tag + OUTCOMES[pick]["controls"][r["control"]]})
            elif r["check"] in labels and (r["control"] == prim or r["check"] == "spillover"):
                rows.append(r.to_dict() | {"row": labels[r["check"]]})
        rows = pd.DataFrame(rows)
        rows["row"] = rows["row"].str.wrap(34).str.replace("\n", "<br>")
        st.plotly_chart(charts.forest(rows, {}), width="stretch")
    with right:
        st.subheader("A fake toll, one year early")
        panel = get_panel(pick, prim, "all", "all", "volume")
        fake = placebo_year(panel, did, W["holdout"], W["baseline"])
        real = did(panel, W["baseline"], W["year_one"])
        x, y = st.columns(2)
        x.metric("Fake toll in January 2024", signed(fake.pct))
        y.metric("Real toll in January 2025", signed(real.pct))
        st.write(
            "No toll began in January 2024, so the fake effect should be near zero. "
            "Whatever it shows is how far the groups drift apart on their own."
        )
        st.subheader("How wrong could the comparison be?")
        sens = drift_sensitivity(real, fake)
        st.plotly_chart(charts.sensitivity_chart(sens["curve"]), width="stretch")
        m = sens["breakdown_m"]
        st.write(
            "The interval already includes zero."
            if m == 0
            else f"The result holds until the hidden bias is **{m:.1f} times** last year's drift."
        )

# --- Data and limits ---
with about:
    st.subheader("Vehicles entering the zone")
    entries = load("zone_entries").groupby("date")["entries"].sum().asfreq("D")
    st.plotly_chart(charts.entries_chart(entries), width="stretch")
    st.write(
        "Counting began on the day the toll did, so there is no 'before' and no causal "
        "estimate. It is shown for scale only."
    )
    st.subheader("What these numbers cannot tell you")
    st.markdown(
        "- **Spillovers.** Many riders who enter the subway outside the zone are heading into it. "
        "If they switched from driving, the comparison stations rose too, and the subway estimate "
        "is too low.\n"
        "- **Other changes in 2025.** Offices called workers back and fare enforcement grew. "
        "Subway counts only include paid entries, so less turnstile jumping looks like more "
        "riders. Anything that hit the zone and its comparison group differently is mixed in.\n"
        "- **Speeds** come from Uber and Lyft trips. They describe those trips, not every car.\n"
        "- **One city, one policy.** There is a single treated zone, so uncertainty is larger than "
        "the number of stations suggests. The intervals account for this in part."
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Outcome": s["label"],
                    "Data through": s["data_through"],
                    "Treated units": s["n_treated"],
                    "Comparison units": s["n_control"],
                    "Left out": s["n_excluded"],
                }
                for s in summary.values()
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.write(
        "Sources: MTA (data.ny.gov), NYC Taxi and Limousine Commission trip records, and the "
        "Federal Transit Administration's National Transit Database."
    )
