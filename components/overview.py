"""Overview return charts and ranking list."""
from base64 import b64encode

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.theme import CHART, COLORS, PINE, RULE, RUST
from config import BENCHMARK_TICKER
from utils.formatting import fmt_pct


def returns_chart(paths, benchmark, mode, ticker):
    chart = go.Figure()
    if mode == "All stocks":
        lines = paths.items()
    elif mode == "Stock":
        lines = [(ticker, paths[ticker])]
    else:
        lines = [("Basket", paths.mean(axis=1))]
    for i, (name, series) in enumerate(lines):
        chart.add_scatter(x=series.index, y=series, mode="lines", name=name,
                          line=dict(color=COLORS[i % len(COLORS)], width=2))
    if benchmark is not None:
        chart.add_scatter(x=benchmark.index, y=benchmark, name=BENCHMARK_TICKER,
                          mode="lines", line=dict(color=RUST, dash="dash", width=1.7))
    chart.update_traces(hovertemplate="%{y:+.2%}<extra>%{fullData.name}</extra>")
    chart.update_layout(**CHART, height=315, margin=dict(l=0, r=10, t=10, b=0),
                        hovermode="x unified", legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    chart.update_yaxes(tickformat=".1%", gridcolor=RULE, zerolinecolor="#AEA998")
    chart.update_xaxes(showgrid=False)
    return chart


def sparkline(series, color):
    stride = max(1, len(series) // 65)
    sample = series.iloc[::stride]
    if sample.index[-1] != series.index[-1]:
        sample = pd.concat([sample, series.tail(1)])
    span = sample.max() - sample.min()
    ys = 26 - 23 * (sample - sample.min()) / span if span else [14] * len(sample)
    points = " ".join(f"{i*100/(len(sample)-1):.1f},{y:.1f}" for i, y in enumerate(ys))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 29"
                preserveAspectRatio="none"><polyline vector-effect="non-scaling-stroke"
                points="{points}" stroke="{color}" stroke-width="1.5" fill="none"/></svg>"""
    uri = b64encode(svg.encode()).decode("ascii")
    return f'<img alt="" class="strata-spark" src="data:image/svg+xml;base64,{uri}">'


def compare_stock(symbol):
    st.session_state.primary_ticker = symbol
    st.session_state.overview_mode = "Stock"


def rankings(paths):
    with st.container(key="rankings", gap="small"):
        st.subheader("Basket returns")
        for symbol, value in paths.iloc[-1].sort_values(ascending=False).items():
            label, trend, change = st.columns([1, 1.3, 1], vertical_alignment="center")
            color = PINE if value >= 0 else RUST
            label.button(symbol, type="tertiary", key=f"compare_{symbol}",
                         on_click=compare_stock, args=(symbol,), help="Compare with the benchmark")
            trend.html(sparkline(paths[symbol], color))
            change.html(f'<div class="strata-value" style="color:{color}">{fmt_pct(value, 1)}</div>')
