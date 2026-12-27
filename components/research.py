"""Shared chart styling and compact comparison rows for research pages."""
from html import escape

import plotly.graph_objects as go
import streamlit as st

from components.theme import CHART, PINE, RULE, RUST


def series_chart(series, *, height=340, percent=False, drawdown=False):
    fig = go.Figure()
    for i, (label, values) in enumerate(series.items()):
        fig.add_scatter(
            x=values.index, y=values, name=label, mode="lines",
            line=dict(width=2 if not i else 1.6, color=RUST if drawdown or i else PINE,
                      dash="dash" if i else "solid"),
            fill="tozeroy" if drawdown else None, fillcolor="rgba(151,72,46,.14)",
            hovertemplate=("%{y:+.2%}" if percent else "$%{y:,.2f}") + "<extra>%{fullData.name}</extra>",
        )
    fig.update_layout(**CHART, height=height, margin=dict(l=0, r=10, t=12, b=0),
                      hovermode="x unified", showlegend=len(series) > 1,
                      legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=RULE, zerolinecolor=RULE, tickprefix="" if percent else "$",
                     tickformat=".1%" if percent else ",.0f")
    return fig


def value_rows(values, *, weights=False, scale=None):
    """Render signed return bars or portfolio weights on a consistent scale."""
    scale = 1 if weights else max(scale or values.abs().max(), 1e-9)
    rows = []
    for symbol, value in values.items():
        color = PINE if value >= 0 else RUST
        size = abs(value) / scale
        label = f"{value:.2%}" if weights else f"{value:+.2%}"
        rows.append(f'<div class="research-row"><b>{escape(symbol)}</b>'
                    f'<span><i style="width:{size:.3%};background:{color}"></i></span>'
                    f'<span class="strata-value" style="color:{color}">{label}</span></div>')
    st.html('<div class="research-rows">' + "".join(rows) + '</div>')
