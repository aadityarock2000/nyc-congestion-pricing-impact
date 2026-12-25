"""Plotly figures for the dashboard. Colors follow the entity: blue is always the zone."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from cpricing.estimators.base import pct

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, SHADE = "#191919", "#666666", "#e4e4e4", "#f3f3f3"
METHOD_COLORS = {"did": BLUE, "sc": ORANGE, "sdid": AQUA}


def _layout(fig: go.Figure, height: int, ysuffix: str = "", **kw) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(color=INK, size=13),
        hovermode="x unified",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
        **kw,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont_color=MUTED)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, ticksuffix=ysuffix, tickfont_color=MUTED)
    return fig


def _start_line(fig, when):
    fig.add_vline(x=when, line=dict(color=INK, width=1, dash="dash"))
    fig.add_annotation(
        x=when,
        y=1,
        yref="paper",
        text="Toll starts",
        showarrow=False,
        xanchor="left",
        yanchor="top",
        xshift=5,
        font=dict(color=MUTED, size=12),
    )


def path_chart(actual: pd.Series, counter: pd.Series, baseline, start, smooth: int) -> go.Figure:
    """Actual against the estimated no-toll path, indexed to the baseline average."""
    in_base = (actual.index >= baseline[0]) & (actual.index < baseline[1])
    level = actual[in_base].mean()
    fig = go.Figure()
    fig.add_vrect(x0=baseline[0], x1=baseline[1], fillcolor=SHADE, line_width=0, layer="below")
    for s, name, color, dash in (
        (counter, "Estimated without the toll", ORANGE, "dot"),
        (actual, "Actual", BLUE, None),
    ):
        idx = 100 * np.exp(s - level).rolling(smooth, min_periods=1, center=True).mean()
        fig.add_scatter(
            x=idx.index,
            y=idx,
            name=name,
            mode="lines",
            line=dict(color=color, width=2, dash=dash),
            hovertemplate="%{y:.1f}<extra>" + name + "</extra>",
        )
    _start_line(fig, start)
    fig.update_yaxes(title_text="Baseline average = 100", title_font_color=MUTED)
    return _layout(fig, 380)


def event_chart(ev: pd.DataFrame, baseline, start) -> go.Figure:
    e, lo, hi = pct(ev["effect"]), pct(ev["lo"]), pct(ev["hi"])
    x = ev["period"] + pd.Timedelta(days=45)
    q = ev["period"].dt.year.astype(str) + " Q" + ev["period"].dt.quarter.astype(str)
    fig = go.Figure()
    fig.add_vrect(x0=baseline[0], x1=baseline[1], fillcolor=SHADE, line_width=0, layer="below")
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.add_scatter(
        x=x,
        y=e,
        mode="markers",
        marker=dict(color=BLUE, size=10, line=dict(color="white", width=1)),
        error_y=dict(
            type="data",
            symmetric=False,
            array=hi - e,
            arrayminus=e - lo,
            width=0,
            thickness=2,
            color=BLUE,
        ),
        customdata=np.column_stack([q, lo, hi]),
        showlegend=False,
        hovertemplate="%{customdata[0]}: %{y:.1f}%<br>95% interval %{customdata[1]:.1f}% to "
        "%{customdata[2]:.1f}%<extra></extra>",
    )
    _start_line(fig, start)
    fig = _layout(fig, 340, ysuffix="%")
    return fig.update_layout(hovermode="closest")


def forest(
    df: pd.DataFrame,
    labels: dict[str, str],
    colors: dict[str, str] | None = None,
    height: int | None = None,
) -> go.Figure:
    """Rows of estimates with intervals. `df` needs row, effect_pct, ci_low_pct, ci_high_pct."""
    fig = go.Figure()
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    groups = df["method"].unique() if colors else [None]
    span = 0.22
    order = list(dict.fromkeys(df["row"]))
    for j, m in enumerate(groups):
        d = df if m is None else df[df["method"] == m]
        off = 0 if m is None else span * ((len(groups) - 1) / 2 - j)
        y = [len(order) - 1 - order.index(r) + off for r in d["row"]]
        color = BLUE if m is None else colors[m]
        fig.add_scatter(
            x=d["effect_pct"],
            y=y,
            mode="markers",
            name=labels.get(m, "") if m else "",
            showlegend=m is not None,
            marker=dict(color=color, size=10, line=dict(color="white", width=1)),
            error_x=dict(
                type="data",
                symmetric=False,
                array=d["ci_high_pct"] - d["effect_pct"],
                arrayminus=d["effect_pct"] - d["ci_low_pct"],
                width=0,
                thickness=2,
                color=color,
            ),
            customdata=np.column_stack([d["row"], d["ci_low_pct"], d["ci_high_pct"]]),
            hovertemplate="%{customdata[0]}<br>%{x:.1f}% (%{customdata[1]:.1f}% to "
            "%{customdata[2]:.1f}%)<extra></extra>",
        )
    fig.update_yaxes(tickvals=list(range(len(order))), ticktext=order[::-1])
    fig = _layout(fig, height or 90 + 58 * len(order))
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(ticksuffix="%", showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, tickfont_color=INK)
    return fig


def sensitivity_chart(curve: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.add_scatter(
        x=curve["m"],
        y=pct(curve["hi"]),
        mode="lines",
        showlegend=False,
        line=dict(color=BLUE, width=1),
        hovertemplate="Upper %{y:.1f}%<extra></extra>",
    )
    fig.add_scatter(
        x=curve["m"],
        y=pct(curve["lo"]),
        mode="lines",
        showlegend=False,
        fill="tonexty",
        fillcolor="rgba(37,125,224,0.15)",
        line=dict(color=BLUE, width=1),
        hovertemplate="Lower %{y:.1f}%<extra></extra>",
    )
    fig.update_xaxes(title_text="Allowed bias, as a multiple of the drift seen in the fake year")
    return _layout(fig, 300, ysuffix="%")


def entries_chart(daily: pd.Series) -> go.Figure:
    s = daily.rolling(7, min_periods=5).mean()  # missing days stay visible as gaps
    fig = go.Figure(
        go.Scatter(
            x=s.index,
            y=s,
            mode="lines",
            line=dict(color=BLUE, width=2),
            hovertemplate="%{y:,.0f}<extra></extra>",
        )
    )
    fig.update_yaxes(
        title_text="Vehicles a day, 7-day average", rangemode="tozero", title_font_color=MUTED
    )
    return _layout(fig, 320)
